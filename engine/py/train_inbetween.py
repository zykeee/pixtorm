"""Local training + evaluation script for the optional 32x32 neural in-betweener.

Builds training triplets from local sources only:
- deterministic smooth transforms (rotate / squash-stretch / shear) of sprites found in
  ``~/.pixtorm/cache/sprites`` (translation is normalized by ``align_to_base`` so pure
  translation triplets are skipped; combined shape changes keep the same grounding);
- coherent consecutive frame triplets found in ``~/.pixtorm/cache/render`` (when present).

Trains a compact PyTorch UNet (<= 2M params) on MPS (or CPU), caps wall time with
``--max-seconds`` (default 150s), and evaluates on held-out triplets against the deterministic
fallback and a repeat-previous-frame baseline. The checkpoint is written under
``~/.pixtorm/models/inbetween/inbetween-32/`` (never into the repository). ``meta.json`` stores
the metrics and whether the neural model beat the fallback; when it does not, ``default_enabled``
is false and the app keeps it opt-in (``inbetween: "neural"``).

Usage:
    python3 engine/py/train_inbetween.py --max-seconds 150 --samples 1200
"""
from __future__ import annotations

import argparse
import json
import math
import os
import sys
import tempfile
import time
from pathlib import Path

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import inbetween as ib  # noqa: E402

SIZE = ib.SIZE


def home_root() -> Path:
    return Path(os.environ.get("PIXTORM_HOME") or (Path.home() / ".pixtorm"))


def load_rgba(path: Path) -> np.ndarray | None:
    try:
        img = Image.open(path).convert("RGBA")
    except OSError:
        return None
    if img.size != (SIZE, SIZE):
        img = img.resize((SIZE, SIZE), Image.Resampling.NEAREST)
    arr = np.asarray(img, dtype=np.uint8)
    opaque = arr[..., 3] > 127
    if not opaque.any():
        return None
    out = arr.copy()
    out[..., 3] = np.where(opaque, 255, 0)
    out[~opaque] = 0
    return out


def collect_sprites(limit: int = 160) -> list[np.ndarray]:
    root = home_root()
    paths = sorted((root / "cache" / "sprites").glob("*.png"))
    sprites = []
    seen: set[bytes] = set()
    for path in paths:
        arr = load_rgba(path)
        if arr is None:
            continue
        key = arr.tobytes()
        if key in seen:
            continue
        seen.add(key)
        sprites.append(arr)
        if len(sprites) >= limit:
            break
    return sprites


# ---------------------------------------------------------------------------
# Deterministic transforms (nearest neighbour, pivot at bbox bottom centre)
# ---------------------------------------------------------------------------

def _pivot(sprite: np.ndarray):
    bb = ib.bbox(sprite)
    if bb is None:
        return 15.5, 31.0
    y0, x0, y1, x1 = bb
    return (x0 + x1) / 2.0, float(y1)


def _sample(sprite: np.ndarray, sx: np.ndarray, sy: np.ndarray) -> np.ndarray:
    h, w = sprite.shape[:2]
    ix = np.rint(sx).astype(int)
    iy = np.rint(sy).astype(int)
    valid = (ix >= 0) & (ix < w) & (iy >= 0) & (iy < h)
    src = sprite[iy.clip(0, h - 1), ix.clip(0, w - 1)]
    keep = valid & (src[..., 3] > 127)
    out = np.zeros_like(sprite)
    out[keep] = src[keep]
    out[keep, 3] = 255
    return out


def apply_transform(sprite: np.ndarray, kind: str, param) -> np.ndarray:
    px, py = _pivot(sprite)
    yy, xx = np.mgrid[0:SIZE, 0:SIZE].astype(np.float64)
    if kind == "rotate":
        angle = math.radians(float(param))
        c, s = math.cos(angle), math.sin(angle)
        dx, dy = xx - px, yy - py
        sx = px + c * dx + s * dy
        sy = py - s * dx + c * dy
        return _sample(sprite, sx, sy)
    if kind == "squash":
        sxk, syk = float(param[0]), float(param[1])
        sx = px + (xx - px) / max(0.2, sxk)
        sy = py + (yy - py) / max(0.2, syk)
        return _sample(sprite, sx, sy)
    if kind == "shear":
        k = float(param)
        sx = xx - k * (py - yy)
        sy = yy
        return _sample(sprite, sx, sy)
    return sprite.copy()


def transform_param(kind: str, t: float, pa, pb):
    if kind == "rotate":
        return pa + (pb - pa) * t
    if kind == "squash":
        return (pa[0] + (pb[0] - pa[0]) * t, pa[1] + (pb[1] - pa[1]) * t)
    return pa + (pb - pa) * t


def finalize(sprite: np.ndarray, frame: np.ndarray, palette_lock: bool = True) -> np.ndarray:
    return ib.finalize_frame(sprite, frame, palette_lock=palette_lock)


def _random_params(kind: str, rng: np.random.Generator):
    if kind == "rotate":
        return (
            (float(rng.uniform(-22.0, -4.0)), float(rng.uniform(4.0, 22.0)))
            if rng.random() < 0.5
            else (float(rng.uniform(4.0, 22.0)), float(rng.uniform(-22.0, -4.0)))
        )
    if kind == "squash":
        sx_a, sy_a = float(rng.uniform(0.78, 1.22)), float(rng.uniform(0.8, 1.2))
        sx_b, sy_b = float(rng.uniform(0.78, 1.22)), float(rng.uniform(0.8, 1.2))
        if abs(sx_a - sx_b) + abs(sy_a - sy_b) < 0.12:
            sx_b = min(1.3, sx_a + (0.14 if sx_a < 1.0 else -0.14))
            sy_b = max(0.7, sy_a + (0.1 if sy_a < 1.0 else -0.1))
        return (sx_a, sy_a), (sx_b, sy_b)
    return (
        (float(rng.uniform(-0.35, -0.08)), float(rng.uniform(0.08, 0.35)))
        if rng.random() < 0.5
        else (float(rng.uniform(0.08, 0.35)), float(rng.uniform(-0.35, -0.08)))
    )


def make_synthetic_samples(sprites: list[np.ndarray], n: int, rng: np.random.Generator,
                           desc: str = "synthetic") -> list[dict]:
    samples: list[dict] = []
    kinds = ("rotate", "squash", "shear")
    attempts = 0
    while len(samples) < n and attempts < n * 8 and sprites:
        attempts += 1
        sprite = sprites[int(rng.integers(0, len(sprites)))]
        kind = kinds[int(rng.integers(0, len(kinds)))]
        pa, pb = _random_params(kind, rng)
        t = float(rng.choice([1.0 / 3.0, 0.5, 2.0 / 3.0]))
        pm = transform_param(kind, t, pa, pb)
        a = finalize(sprite, apply_transform(sprite, kind, pa))
        b = finalize(sprite, apply_transform(sprite, kind, pb))
        mid = finalize(sprite, apply_transform(sprite, kind, pm))
        if np.array_equal(a, b) or np.array_equal(mid, a) or np.array_equal(mid, b):
            continue
        samples.append({"a": a, "b": b, "target": mid, "base": sprite, "t": t,
                        "desc": desc, "kind": kind})
    return samples


def collect_render_samples(limit: int = 240) -> list[dict]:
    render_root = home_root() / "cache" / "render"
    if not render_root.is_dir():
        return []
    samples: list[dict] = []
    for directory in sorted(render_root.iterdir()):
        if not directory.is_dir():
            continue
        frames = [load_rgba(p) for p in sorted(directory.glob("frame_*.png"))]
        frames = [f for f in frames if f is not None]
        if len(frames) < 3:
            continue
        for i in range(len(frames) - 2):
            a, mid, b = frames[i], frames[i + 1], frames[i + 2]
            if np.array_equal(a, mid) or np.array_equal(mid, b) or np.array_equal(a, b):
                continue
            base = a
            a2 = finalize(base, a)
            mid2 = finalize(base, mid)
            b2 = finalize(base, b)
            if np.array_equal(a2, b2) or np.array_equal(mid2, a2) or np.array_equal(mid2, b2):
                continue
            samples.append({"a": a2, "b": b2, "target": mid2, "base": base, "t": 0.5,
                            "desc": "render", "kind": "render"})
            if len(samples) >= limit:
                return samples
    return samples


# ---------------------------------------------------------------------------
# Metrics + training
# ---------------------------------------------------------------------------

def pixel_mae(out: np.ndarray, target: np.ndarray) -> float:
    return float(np.abs(out.astype(np.float32) - target.astype(np.float32)).mean() / 255.0)


def silhouette_iou(out: np.ndarray, target: np.ndarray) -> float:
    a = out[..., 3] > 127
    b = target[..., 3] > 127
    union = int((a | b).sum())
    if union == 0:
        return 1.0
    return float((a & b).sum()) / union


def _infer(model, a, b, t, device: str) -> np.ndarray:
    torch = ib._torch()
    xa = ib.rgba_to_model_torch(a, device)
    xb = ib.rgba_to_model_torch(b, device)
    with torch.inference_mode():
        out = model(xa, xb, float(t))
    return ib.model_to_rgba_torch(out)[0]


def evaluate_samples(model, samples: list[dict], device: str) -> dict:
    torch = ib._torch()
    sums = {
        "baseline_no_inbetween": {"mae": 0.0, "iou": 0.0, "palette": 0.0},
        "deterministic": {"mae": 0.0, "iou": 0.0, "palette": 0.0},
        "neural": {"mae": 0.0, "iou": 0.0, "palette": 0.0},
    }
    raw_palette = 0.0
    if not samples:
        return {"n": 0, "metrics": sums, "neural_raw_palette_fraction": 1.0}
    for item in samples:
        a, b, target, base, t = item["a"], item["b"], item["target"], item["base"], item["t"]
        baseline = finalize(base, a)
        det = ib.deterministic_inbetween(a, b, base, t, palette_lock=True)
        raw = _infer(model, a, b, t, device)
        neural = ib.finalize_frame(base, raw, palette_lock=True)
        for name, out in (("baseline_no_inbetween", baseline), ("deterministic", det), ("neural", neural)):
            sums[name]["mae"] += pixel_mae(out, target)
            sums[name]["iou"] += silhouette_iou(out, target)
            sums[name]["palette"] += ib.palette_fraction(out, base)
        raw_palette += ib.palette_fraction(raw, base)
    n = len(samples)
    metrics = {
        name: {k: round(v / n, 6) for k, v in vals.items()} for name, vals in sums.items()
    }
    return {"n": n, "metrics": metrics, "neural_raw_palette_fraction": round(raw_palette / n, 6)}


def _tensors(samples: list[dict], device: str):
    torch = ib._torch()
    a = ib.rgba_to_model_torch(np.stack([s["a"] for s in samples]), device)
    b = ib.rgba_to_model_torch(np.stack([s["b"] for s in samples]), device)
    target = ib.rgba_to_model_torch(np.stack([s["target"] for s in samples]), device)
    t = torch.tensor([s["t"] for s in samples], dtype=torch.float32, device=device)
    return a, b, target, t


def loss_fn(pred, target):
    torch = ib._torch()
    opaque = (target[:, 3:4] > 0).float()
    rgb_l1 = ((pred[:, :3] - target[:, :3]).abs().mean(dim=1, keepdim=True) * opaque).sum() / (opaque.sum() * 3.0 + 1e-6)
    alpha_l1 = (pred[:, 3:4] - target[:, 3:4]).abs().mean()
    return rgb_l1 + 1.5 * alpha_l1


def save_contact_sheet(path: Path, model, samples: list[dict], device: str, scale: int = 4) -> str:
    if not samples:
        return ""
    rows = samples[:6]
    cols = 5
    cell = SIZE * scale
    gap = 2
    img = Image.new("RGBA", (cols * cell + (cols - 1) * gap, len(rows) * cell + (len(rows) - 1) * gap),
                    (40, 40, 44, 255))
    for r, item in enumerate(rows):
        a, b, target, base, t = item["a"], item["b"], item["target"], item["base"], item["t"]
        frames = [
            a,
            ib.deterministic_inbetween(a, b, base, t, palette_lock=True),
            ib.finalize_frame(base, _infer(model, a, b, t, device), palette_lock=True),
            target,
            b,
        ]
        for c, frame in enumerate(frames):
            img.paste(Image.fromarray(frame, "RGBA").resize((cell, cell), Image.Resampling.NEAREST),
                      (c * (cell + gap), r * (cell + gap)))
    path.parent.mkdir(parents=True, exist_ok=True)
    img.save(path)
    return str(path)


def train(args) -> dict:
    torch = ib._torch()
    if args.seed is not None:
        torch.manual_seed(args.seed)
        np.random.seed(args.seed)
    device = ib.pick_device(args.device)
    rng = np.random.default_rng(args.seed)
    sprites = collect_sprites()
    if not sprites:
        raise SystemExit("no local sprites found in ~/.pixtorm/cache/sprites")
    print(f"[train-inbetween] device={device} sprites={len(sprites)}")
    train_samples = make_synthetic_samples(sprites, args.samples, rng, desc="synthetic-train")
    val_samples = make_synthetic_samples(sprites, args.val_samples, rng, desc="synthetic-val")
    real = collect_render_samples(args.real_samples)
    n_real_train = int(len(real) * 0.7)
    real_train, real_val = real[:n_real_train], real[n_real_train:]
    train_all = train_samples + real_train
    print(f"[train-inbetween] train={len(train_all)} (synthetic={len(train_samples)}, render={len(real_train)}) "
          f"val={len(val_samples)} real_val={len(real_val)}")

    model = ib._build_net(args.base_channels)
    model.to(device)
    params = sum(p.numel() for p in model.parameters())
    print(f"[train-inbetween] params={params:,}")

    opt = torch.optim.AdamW(model.parameters(), lr=args.lr, weight_decay=1e-4)
    batch = int(args.batch_size)
    steps_per_epoch = max(1, math.ceil(len(train_all) / batch))
    scheduler = torch.optim.lr_scheduler.CosineAnnealingLR(opt, T_max=max(1, args.max_epochs), eta_min=1e-4)

    a_tr, b_tr, target_tr, t_tr = _tensors(train_all, device)
    a_va, b_va, target_va, t_va = _tensors(val_samples, device)

    best_val = float("inf")
    best_state = None
    epochs_done = 0
    t0 = time.time()
    rng_epoch = np.random.default_rng(args.seed + 1)
    for epoch in range(int(args.max_epochs)):
        if time.time() - t0 > args.max_seconds:
            break
        model.train()
        order = rng_epoch.permutation(len(train_all))
        total_loss = 0.0
        for start in range(0, len(order), batch):
            if time.time() - t0 > args.max_seconds:
                break
            idx = torch.as_tensor(order[start:start + batch], dtype=torch.long, device=device)
            pred = model(a_tr[idx], b_tr[idx], t_tr[idx])
            loss = loss_fn(pred, target_tr[idx])
            opt.zero_grad(set_to_none=True)
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            opt.step()
            total_loss += float(loss.detach().cpu()) * len(idx)
        scheduler.step()
        epochs_done += 1
        model.eval()
        val_loss = 0.0
        with torch.inference_mode():
            for start in range(0, len(val_samples), batch):
                end = min(len(val_samples), start + batch)
                pred = model(a_va[start:end], b_va[start:end], t_va[start:end])
                val_loss += float(loss_fn(pred, target_va[start:end]).detach().cpu()) * (end - start)
        val_loss /= max(1, len(val_samples))
        if val_loss < best_val:
            best_val = val_loss
            best_state = {k: v.detach().cpu().clone() for k, v in model.state_dict().items()}
        if epoch == 0 or (epoch + 1) % 5 == 0:
            print(f"[train-inbetween] epoch {epoch + 1} train_loss={total_loss / len(train_all):.4f} "
                  f"val_loss={val_loss:.4f} elapsed={time.time() - t0:.1f}s")
    if best_state is not None:
        model.load_state_dict(best_state)
    model.eval()
    train_seconds = time.time() - t0

    val_eval = evaluate_samples(model, val_samples, device)
    real_eval = evaluate_samples(model, real_val, device)
    val_metrics = val_eval["metrics"]
    neural_better = bool(
        val_eval["n"] > 0
        and val_metrics["neural"]["mae"] < val_metrics["deterministic"]["mae"] * 0.98
        and val_metrics["neural"]["iou"] >= val_metrics["deterministic"]["iou"] - 0.005
    )
    real_neural_better = None
    if real_eval["n"] > 0:
        rm = real_eval["metrics"]
        real_neural_better = bool(
            rm["neural"]["mae"] < rm["deterministic"]["mae"] * 0.98
            and rm["neural"]["iou"] >= rm["deterministic"]["iou"] - 0.005
        )

    tmp_dir = Path(tempfile.gettempdir()) / "pixtorm-inbetween-eval"
    sheets = {
        "synthetic": save_contact_sheet(tmp_dir / "contact-synthetic.png", model, val_samples, device),
    }
    if real_val:
        sheets["render"] = save_contact_sheet(tmp_dir / "contact-render.png", model, real_val, device)

    meta = {
        "model_name": ib.MODEL_NAME,
        "architecture": "compact-unet-32",
        "config": {"base_ch": int(args.base_channels)},
        "params": int(params),
        "device": device,
        "seed": int(args.seed),
        "data": {
            "synthetic_train": len(train_samples),
            "render_train": len(real_train),
            "val": len(val_samples),
            "render_val": len(real_val),
            "sprites": len(sprites),
            "transforms": ["rotate", "squash", "shear"],
        },
        "training": {
            "epochs_done": epochs_done,
            "max_epochs": int(args.max_epochs),
            "seconds": round(train_seconds, 2),
            "batch_size": batch,
            "lr": float(args.lr),
            "max_seconds": int(args.max_seconds),
        },
        "eval_synthetic": val_eval,
        "eval_render": real_eval,
        "neural_better_than_fallback": neural_better,
        "real_render_neural_better": real_neural_better,
        "default_enabled": neural_better,
        "contact_sheets": sheets,
    }
    out_dir = Path(args.out_dir).expanduser() if args.out_dir else ib.default_model_dir()
    out_dir.mkdir(parents=True, exist_ok=True)
    torch.save({"state_dict": model.state_dict(), "config": {"base_ch": int(args.base_channels)},
                "meta": meta}, out_dir / "model.pt")
    (out_dir / "meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    print(f"[train-inbetween] saved checkpoint -> {out_dir / 'model.pt'}")
    for name, payload in (("synthetic", val_eval), ("render", real_eval)):
        m = payload["metrics"]
        print(f"[train-inbetween] eval {name} (n={payload['n']}):")
        for key in ("baseline_no_inbetween", "deterministic", "neural"):
            print(f"    {key:22s} mae={m[key]['mae']:.4f} iou={m[key]['iou']:.4f} "
                  f"palette={m[key]['palette']:.4f}")
        print(f"    neural_raw_palette={payload['neural_raw_palette_fraction']:.4f}")
    print(f"[train-inbetween] neural_better_than_fallback={neural_better} "
          f"default_enabled={neural_better} real_render_neural_better={real_neural_better}")
    for name, path in sheets.items():
        if path:
            print(f"[train-inbetween] contact sheet ({name}): {path}")
    return meta


def main(argv=None):
    parser = argparse.ArgumentParser(description="Train local 32x32 in-between model")
    parser.add_argument("--samples", type=int, default=1200)
    parser.add_argument("--val-samples", type=int, default=160)
    parser.add_argument("--real-samples", type=int, default=240)
    parser.add_argument("--batch-size", type=int, default=24)
    parser.add_argument("--max-epochs", type=int, default=60)
    parser.add_argument("--max-seconds", type=int, default=150)
    parser.add_argument("--lr", type=float, default=1e-3)
    parser.add_argument("--seed", type=int, default=7)
    parser.add_argument("--base-channels", type=int, default=ib.DEFAULT_BASE_CHANNELS)
    parser.add_argument("--device", default=None)
    parser.add_argument("--out-dir", default=None)
    args = parser.parse_args(argv)
    train(args)


if __name__ == "__main__":
    main()
