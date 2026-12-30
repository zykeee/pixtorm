"""Local in-between frame generation for planned/custom keyframe motions.

Two backends are provided, both fully offline and deterministic at inference:

- ``deterministic``: pure pixel operations (no model). It resamples each key pose from its
  own silhouette bbox into the linearly interpolated bbox (nearest neighbour), blends colours
  by the interpolation weight ``t``, unions the silhouettes, and then snaps every opaque pixel
  to the base sprite palette and aligns the result to the base baseline. It never invents
  colours and never shifts the ground line, but it cannot infer articulation: large silhouette
  changes produce a slight double-exposure / ghosting because both keyframe shapes are present
  at once.

- ``neural``: an optional small PyTorch network (32x32 RGBA, MPS/CPU, <2M params) loaded from
  local weights under ``~/.pixtorm/models/inbetween/inbetween-32/model.pt`` (or
  ``PIXTORM_INBETWEEN_MODEL``). No weights are bundled in the repository. Its output is still
  snapped to the base palette and aligned to the base baseline exactly like every other frame.

The helper ``expand_keyframes`` inserts 1-2 in-between frames between consecutive different
keyframes within a total frame budget (default cap 12) and preserves the base start/end
semantics of one-shots and the loop seam of loops.
"""
from __future__ import annotations

import json
import os
import sys
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
_VENDOR = HERE / "vendor" / "solstice_nodes"
if str(_VENDOR) not in sys.path:
    sys.path.insert(0, str(_VENDOR))

SIZE = 32
MODEL_NAME = "inbetween-32"
DEFAULT_MAX_FRAMES = 12
MAX_PER_TRANSITION = 2
# In `auto` mode, skip in-betweens when consecutive key poses differ more than this fraction of
# their opaque pixels: local training (smooth transforms + cached triples) ghosts/smears on large
# articulated pose changes, so those transitions keep a clean hard cut instead.
AUTO_MAX_CHANGE = 0.35
DEFAULT_BASE_CHANNELS = 24


def _idle():
    from pixelart import idle as sol_idle

    return sol_idle


def _as_rgba(frame) -> np.ndarray:
    arr = np.asarray(frame, dtype=np.uint8)
    if arr.ndim != 3 or arr.shape[:2] != (SIZE, SIZE) or arr.shape[2] != 4:
        raise ValueError(f"expected a {SIZE}x{SIZE}x4 RGBA frame, got shape {arr.shape}")
    out = arr.copy()
    opaque = out[..., 3] > 127
    out[..., 3] = np.where(opaque, 255, 0)
    out[~opaque] = 0
    return out


def _opaque(frame: np.ndarray) -> np.ndarray:
    return frame[..., 3] > 127


def bbox(frame: np.ndarray):
    ys, xs = np.nonzero(_opaque(frame))
    if len(ys) == 0:
        return None
    return int(ys.min()), int(xs.min()), int(ys.max()), int(xs.max())


def _bbox_centre(frame: np.ndarray):
    bb = bbox(frame)
    if bb is None:
        return None
    return (bb[1] + bb[3]) / 2.0, (bb[0] + bb[2]) / 2.0


def shift_rgba(frame: np.ndarray, dy: int = 0, dx: int = 0) -> np.ndarray:
    if dy == 0 and dx == 0:
        return frame.copy()
    h, w = frame.shape[:2]
    out = np.zeros_like(frame)
    out[max(dy, 0):h + min(dy, 0), max(dx, 0):w + min(dx, 0)] = frame[
        max(-dy, 0):h + min(-dy, 0), max(-dx, 0):w + min(-dx, 0)
    ]
    return out


def align_to_base(base: np.ndarray, frame: np.ndarray) -> np.ndarray:
    """Translate ``frame`` so its silhouette centre matches the base and its feet sit on the base baseline."""
    bb, fb = bbox(base), bbox(frame)
    if fb is None or bb is None:
        return frame.copy()
    dx = int(round(((bb[1] + bb[3]) / 2.0) - ((fb[1] + fb[3]) / 2.0)))
    dy = bb[2] - fb[2]
    if dx == 0 and dy == 0:
        return frame.copy()
    return shift_rgba(frame, dy, dx)


def palette_of(base: np.ndarray) -> set[tuple[int, int, int]]:
    base = np.asarray(base, dtype=np.uint8)
    px = base[..., :3][base[..., 3] > 127]
    return {tuple(int(v) for v in row) for row in px}


def palette_fraction(frame: np.ndarray, base: np.ndarray) -> float:
    """Fraction of opaque pixels whose colour exists in the base sprite's opaque palette."""
    frame = np.asarray(frame, dtype=np.uint8)
    pal = palette_of(base)
    opaque = frame[..., 3] > 127
    total = int(opaque.sum())
    if total == 0:
        return 1.0
    if not pal:
        return 0.0
    px = frame[..., :3][opaque]
    inside = sum(1 for row in px if tuple(int(v) for v in row) in pal)
    return inside / total


def _snap(base: np.ndarray, frame: np.ndarray) -> np.ndarray:
    snapped = _idle().snap_to_sprite(frame[None], base)[0]
    return _as_rgba(snapped)


def finalize_frame(base: np.ndarray, frame: np.ndarray, palette_lock: bool = True) -> np.ndarray:
    """Safety net for any generated frame: binary alpha, optional palette lock, baseline alignment."""
    base = _as_rgba(base)
    frame = _as_rgba(frame)
    if palette_lock:
        frame = _snap(base, frame)
    return align_to_base(base, frame)


def _warp_bbox(frame: np.ndarray, src_bbox, dst_bbox) -> np.ndarray:
    fy0, fx0, fy1, fx1 = src_bbox
    ty0, tx0, ty1, tx1 = dst_bbox
    fh, fw = max(1, fy1 - fy0 + 1), max(1, fx1 - fx0 + 1)
    th, tw = max(1, ty1 - ty0 + 1), max(1, tx1 - tx0 + 1)
    yy, xx = np.mgrid[0:SIZE, 0:SIZE].astype(np.float64)
    sx = fx0 + (xx - tx0) * ((fw - 1) / (tw - 1) if tw > 1 else 0.0)
    sy = fy0 + (yy - ty0) * ((fh - 1) / (th - 1) if th > 1 else 0.0)
    ix = np.rint(sx).astype(int)
    iy = np.rint(sy).astype(int)
    inside = (xx >= tx0) & (xx <= tx1) & (yy >= ty0) & (yy <= ty1)
    valid = inside & (ix >= 0) & (ix < SIZE) & (iy >= 0) & (iy < SIZE)
    src = frame[np.clip(iy, 0, SIZE - 1), np.clip(ix, 0, SIZE - 1)]
    keep = valid & (src[..., 3] > 127)
    out = np.zeros_like(frame)
    out[keep] = src[keep]
    out[keep, 3] = 255
    return out


def deterministic_inbetween(a, b, base, t: float = 0.5, palette_lock: bool = True) -> np.ndarray:
    """Model-free in-between: bbox morph + colour blend + palette lock + baseline alignment.

    Both keyframes are nearest-neighbour resampled from their own silhouette bbox into the
    linearly interpolated bbox, cross-faded by ``t`` and unioned in alpha. It tracks smooth
    shape changes (squash, shear, small rotation) better than a plain cross-fade, but large
    pose changes still show a double-exposure because it does not infer articulation.
    """
    a = _as_rgba(a)
    b = _as_rgba(b)
    base = _as_rgba(base)
    w = float(max(0.0, min(1.0, t)))
    if np.array_equal(a, b):
        return finalize_frame(base, a, palette_lock=palette_lock)
    ba, bb = bbox(a), bbox(b)
    if ba is None or bb is None:
        out = a.copy() if ba is None else b.copy()
        return finalize_frame(base, out, palette_lock=palette_lock)
    y0 = int(round(ba[0] + (bb[0] - ba[0]) * w))
    x0 = int(round(ba[1] + (bb[1] - ba[1]) * w))
    y1 = int(round(ba[2] + (bb[2] - ba[2]) * w))
    x1 = int(round(ba[3] + (bb[3] - ba[3]) * w))
    y0, x0 = max(0, min(SIZE - 1, y0)), max(0, min(SIZE - 1, x0))
    y1, x1 = max(y0, min(SIZE - 1, y1)), max(x0, min(SIZE - 1, x1))
    dst = (y0, x0, y1, x1)
    wa, wb = _warp_bbox(a, ba, dst), _warp_bbox(b, bb, dst)
    ao, bo = _opaque(wa), _opaque(wb)
    both = ao & bo
    only_a = ao & ~bo
    only_b = bo & ~ao
    rgb = np.zeros((SIZE, SIZE, 3), dtype=np.float32)
    rgb[both] = (1.0 - w) * wa[..., :3][both].astype(np.float32) + w * wb[..., :3][both].astype(np.float32)
    rgb[only_a] = wa[..., :3][only_a]
    rgb[only_b] = wb[..., :3][only_b]
    out = np.zeros((SIZE, SIZE, 4), dtype=np.uint8)
    filled = ao | bo
    out[..., :3] = np.clip(np.rint(rgb), 0, 255).astype(np.uint8)
    out[..., 3] = np.where(filled, 255, 0)
    out[~filled] = 0
    return finalize_frame(base, out, palette_lock=palette_lock)


# ---------------------------------------------------------------------------
# Optional neural in-betweener
# ---------------------------------------------------------------------------

def _torch():
    import torch

    return torch


def pick_device(explicit: str | None = None) -> str:
    env = explicit or os.environ.get("PIXTORM_INBETWEEN_DEVICE")
    if env:
        return env
    torch = _torch()
    if torch.cuda.is_available():
        return "cuda"
    if getattr(torch.backends, "mps", None) is not None and torch.backends.mps.is_available():
        return "mps"
    return "cpu"


def _build_net(base_ch: int = DEFAULT_BASE_CHANNELS):
    torch = _torch()
    nn = torch.nn
    F = torch.nn.functional

    class ConvBlock(nn.Module):
        def __init__(self, in_ch: int, out_ch: int, stride: int = 1):
            super().__init__()
            groups = 8 if out_ch % 8 == 0 else 1
            self.net = nn.Sequential(
                nn.Conv2d(in_ch, out_ch, 3, stride=stride, padding=1),
                nn.GroupNorm(groups, out_ch),
                nn.SiLU(),
                nn.Conv2d(out_ch, out_ch, 3, stride=1, padding=1),
                nn.GroupNorm(groups, out_ch),
                nn.SiLU(),
            )

        def forward(self, x):
            return self.net(x)

    class InbetweenNet(nn.Module):
        """Compact UNet: (A, B, t) -> in-between frame in normalized model space."""

        def __init__(self, base_ch: int = DEFAULT_BASE_CHANNELS):
            super().__init__()
            c1 = int(base_ch)
            c2 = c1 * 2
            c3 = c1 * 4
            c4 = c1 * 5 + (8 - (c1 * 5) % 8) % 8
            self.c1, self.c2, self.c3, self.c4 = c1, c2, c3, c4
            self.in_block = ConvBlock(9, c1)
            self.down2 = ConvBlock(c1, c2, stride=2)
            self.down3 = ConvBlock(c2, c3, stride=2)
            self.mid = ConvBlock(c3, c4)
            self.up2 = ConvBlock(c4 + c2, c3)
            self.up1 = ConvBlock(c3 + c1, c2)
            self.head = nn.Conv2d(c2, 4, 1)

        def forward(self, a, b, t):
            if t is None:
                tmap = torch.zeros((a.shape[0], 1, a.shape[2], a.shape[3]), device=a.device, dtype=a.dtype)
            elif isinstance(t, (int, float)):
                tmap = torch.full((a.shape[0], 1, a.shape[2], a.shape[3]), float(t), device=a.device, dtype=a.dtype)
            else:
                tt = t if torch.is_tensor(t) else torch.tensor(t, device=a.device, dtype=a.dtype)
                tmap = tt.reshape(-1, 1, 1, 1).expand(a.shape[0], 1, a.shape[2], a.shape[3])
            x = torch.cat([a, b, tmap], dim=1)
            e1 = self.in_block(x)
            e2 = self.down2(e1)
            e3 = self.down3(e2)
            m = self.mid(e3)
            u2 = F.interpolate(m, scale_factor=2, mode="nearest")
            u2 = self.up2(torch.cat([u2, e2], dim=1))
            u1 = F.interpolate(u2, scale_factor=2, mode="nearest")
            u1 = self.up1(torch.cat([u1, e1], dim=1))
            out = self.head(u1)
            rgb = torch.tanh(out[:, :3])
            alpha = torch.tanh(out[:, 3:4])
            return torch.cat([rgb, alpha], dim=1)

    model = InbetweenNet(base_ch)
    model.eval()
    return model


def rgba_to_model_torch(frame, device="cpu"):
    torch = _torch()
    arr = np.asarray(frame, dtype=np.uint8)
    if arr.ndim == 3:
        arr = arr[None]
    opaque = arr[..., 3:4] > 127
    rgb = np.where(opaque, arr[..., :3].astype(np.float32) / 127.5 - 1.0, 0.0).astype(np.float32)
    alpha = np.where(opaque, 1.0, -1.0).astype(np.float32)
    x = np.concatenate([rgb, alpha], -1).transpose(0, 3, 1, 2)
    return torch.from_numpy(np.ascontiguousarray(x)).to(device)


def model_to_rgba_torch(x):
    torch = _torch()
    x = x.detach().float().clamp(-1, 1).cpu()
    rgb = ((x[:, :3] + 1.0) * 127.5).round().clamp(0, 255)
    opaque = (x[:, 3] > 0).float()
    rgba = torch.cat([rgb * opaque[:, None], opaque[:, None] * 255.0], 1)
    out = rgba.permute(0, 2, 3, 1).to(torch.uint8).numpy()
    return out


def default_model_dir() -> Path:
    root = os.environ.get("PIXTORM_HOME") or str(Path.home() / ".pixtorm")
    return Path(root) / "models" / "inbetween" / MODEL_NAME


def resolve_model_path(explicit: str | None = None) -> Path | None:
    candidates: list[Path] = []
    if explicit:
        candidates.append(Path(str(explicit)).expanduser())
    env = os.environ.get("PIXTORM_INBETWEEN_MODEL")
    if env:
        candidates.append(Path(env).expanduser())
    candidates.append(default_model_dir())
    for raw in candidates:
        p = raw / "model.pt" if raw.is_dir() else raw
        if raw.exists() and p.is_file():
            return p
    return None


def read_model_meta(path: Path) -> dict:
    meta_path = Path(path).with_name("meta.json")
    if not meta_path.is_file():
        return {}
    try:
        raw = json.loads(meta_path.read_text(encoding="utf-8"))
        return raw if isinstance(raw, dict) else {}
    except (OSError, ValueError):
        return {}


class NeuralInbetweener:
    """Loaded local 32x32 in-between network; deterministic single forward pass per frame."""

    def __init__(self, path: str | Path, device: str | None = None):
        torch = _torch()
        self.path = str(path)
        self.device = pick_device(device)
        try:
            ckpt = torch.load(self.path, map_location="cpu", weights_only=False)
        except TypeError:
            ckpt = torch.load(self.path, map_location="cpu")
        if isinstance(ckpt, dict) and "state_dict" in ckpt:
            config = ckpt.get("config") or {}
            state = ckpt["state_dict"]
        else:
            config, state = {}, ckpt
        base_ch = int(config.get("base_ch", DEFAULT_BASE_CHANNELS))
        self.model = _build_net(base_ch)
        self.model.load_state_dict(state)
        self.model.to(self.device).eval()
        for param in self.model.parameters():
            param.requires_grad_(False)
        self.config = {"base_ch": base_ch}

    def infer(self, a, b, t: float) -> np.ndarray:
        torch = _torch()
        a = _as_rgba(a)
        b = _as_rgba(b)
        xa = rgba_to_model_torch(a, self.device)
        xb = rgba_to_model_torch(b, self.device)
        with torch.inference_mode():
            out = self.model(xa, xb, float(t))
        return model_to_rgba_torch(out)[0]


_MODEL_CACHE: dict[tuple[str, str], NeuralInbetweener] = {}


def load_neural(path: str | Path, device: str | None = None) -> NeuralInbetweener:
    resolved = pick_device(device)
    key = (str(Path(path).expanduser().resolve()), resolved)
    cached = _MODEL_CACHE.get(key)
    if cached is not None:
        return cached
    model = NeuralInbetweener(path, resolved)
    _MODEL_CACHE[key] = model
    return model


def neural_inbetween(a, b, base, t: float, model: NeuralInbetweener, palette_lock: bool = True) -> np.ndarray:
    frame = model.infer(a, b, t)
    return finalize_frame(base, frame, palette_lock=palette_lock)


# ---------------------------------------------------------------------------
# Sequence expansion + budget
# ---------------------------------------------------------------------------

def parse_mode(raw) -> str:
    if raw is None:
        return "auto"
    if isinstance(raw, bool):
        return "auto" if raw else "off"
    if isinstance(raw, (int, float)):
        return "auto" if raw else "off"
    text = str(raw).strip().lower()
    if text in ("", "auto", "on", "true", "yes", "1"):
        return "auto"
    if text in ("off", "none", "false", "no", "0", "disabled"):
        return "off"
    if text in ("deterministic", "fallback", "classic"):
        return "deterministic"
    if text in ("neural", "model"):
        return "neural"
    return "auto"


def transition_change(a, b) -> float:
    """Fraction of opaque union pixels whose RGBA changes between two frames."""
    a = _as_rgba(a)
    b = _as_rgba(b)
    union = (a[..., 3] > 127) | (b[..., 3] > 127)
    total = int(union.sum())
    if total == 0:
        return 0.0
    changed = np.any(a != b, axis=-1) & union
    return float(changed.sum()) / float(total)


def allocate_inbetween_counts(n_transitions: int, budget: int, max_per: int = MAX_PER_TRANSITION) -> list[int]:
    """Distribute a frame budget across transitions: 1 each first (evenly spread), then upgrade to 2."""
    if n_transitions <= 0:
        return []
    counts = [0] * n_transitions
    if budget <= 0:
        return counts
    first = min(int(budget), n_transitions)
    if first == n_transitions:
        counts = [1] * n_transitions
    else:
        for j in range(first):
            idx = min(n_transitions - 1, int((j + 0.5) * n_transitions / first))
            while counts[idx] >= 1:
                idx = (idx + 1) % n_transitions
            counts[idx] = 1
    remaining = int(budget) - sum(counts)
    while remaining > 0 and max_per > 1:
        progressed = False
        for idx in range(n_transitions):
            if remaining <= 0:
                break
            if counts[idx] < max_per:
                counts[idx] += 1
                remaining -= 1
                progressed = True
        if not progressed:
            break
    return counts


@dataclass
class ExpandResult:
    frames: list
    meta: dict = field(default_factory=dict)


def _select_method(requested: str, model_path: str | None):
    if requested == "off":
        return "none", None, None
    path = resolve_model_path(model_path) if requested in ("auto", "neural") else None
    if requested == "neural":
        if path is not None:
            return "neural", path, None
        return "deterministic", None, "neural_model_missing"
    if requested == "auto":
        if path is not None:
            meta = read_model_meta(path)
            if meta.get("default_enabled", True):
                return "neural", path, None
            return "deterministic", None, "neural_disabled_by_quality_gate"
        return "deterministic", None, None
    return "deterministic", None, None


def expand_keyframes(frames, base, mode="auto", palette_lock: bool = True,
                     max_frames: int = DEFAULT_MAX_FRAMES, loop: bool = False,
                     model_path: str | None = None, device: str | None = None,
                     progress=None) -> ExpandResult:
    """Insert 1-2 in-between frames between consecutive different frames within ``max_frames``.

    One-shots keep their first/last frame untouched (usually ``base``); loops also interpolate
    the seam from the last frame back to the first, appended after the last frame.
    """
    base = _as_rgba(base)
    frames_in = [_as_rgba(f) for f in frames]
    requested = parse_mode(mode)
    meta = {
        "requested": requested,
        "method": "none",
        "model": "none",
        "inserted": 0,
        "transitions": 0,
    }
    if requested == "off" or len(frames_in) < 2:
        return ExpandResult(frames_in, meta)
    frames_in = [finalize_frame(base, frame, palette_lock) for frame in frames_in]

    transitions: list[tuple[int, int, bool]] = []
    skipped_large = 0
    for i in range(len(frames_in) - 1):
        if np.array_equal(frames_in[i], frames_in[i + 1]):
            continue
        if requested == "auto" and transition_change(frames_in[i], frames_in[i + 1]) > AUTO_MAX_CHANGE:
            skipped_large += 1
            continue
        transitions.append((i, i + 1, False))
    if loop and not np.array_equal(frames_in[-1], frames_in[0]):
        if requested == "auto" and transition_change(frames_in[-1], frames_in[0]) > AUTO_MAX_CHANGE:
            skipped_large += 1
        else:
            transitions.append((len(frames_in) - 1, 0, True))
    meta["transitions"] = len(transitions)
    if skipped_large:
        meta["skipped_transitions"] = skipped_large

    budget = max(0, int(max_frames) - len(frames_in))
    counts = allocate_inbetween_counts(len(transitions), budget)
    if not transitions or sum(counts) == 0:
        return ExpandResult(frames_in, meta)

    method, resolved_path, reason = _select_method(requested, model_path)
    if reason:
        meta["reason"] = reason
    neural = None
    if method == "neural":
        try:
            neural = load_neural(resolved_path, device)
        except Exception as exc:  # noqa: BLE001 - fall back rather than fail the motion
            method = "deterministic"
            meta["reason"] = f"neural_load_failed: {type(exc).__name__}"
    meta["method"] = method
    meta["model"] = MODEL_NAME if method == "neural" else ("deterministic" if method == "deterministic" else "none")

    transition_counts = {(i, j): counts[k] for k, (i, j, _seam) in enumerate(transitions)}
    out: list[np.ndarray] = []
    inserted = 0
    total_insert = int(sum(counts))
    done = 0
    for idx, frame in enumerate(frames_in):
        out.append(frame)
        if idx < len(frames_in) - 1:
            n = transition_counts.get((idx, idx + 1), 0)
            for step in range(1, n + 1):
                t = step / (n + 1)
                mid = _make_inbetween(frames_in[idx], frames_in[idx + 1], base, t, method, neural, palette_lock)
                out.append(mid)
                inserted += 1
                done += 1
                if progress is not None:
                    progress(done / max(1, total_insert), f"In-between {done}/{total_insert}")
    seam_count = 0
    if loop and transitions:
        seam_key = (len(frames_in) - 1, 0)
        seam_count = transition_counts.get(seam_key, 0)
    for step in range(1, seam_count + 1):
        t = step / (seam_count + 1)
        mid = _make_inbetween(frames_in[-1], frames_in[0], base, t, method, neural, palette_lock)
        out.append(mid)
        inserted += 1
        done += 1
        if progress is not None:
            progress(done / max(1, total_insert), f"In-between {done}/{total_insert}")
    meta["inserted"] = inserted
    if inserted == 0:
        meta["method"] = "none"
        meta["model"] = "none"
    return ExpandResult(out, meta)


def _make_inbetween(a, b, base, t, method, neural, palette_lock) -> np.ndarray:
    if method == "neural" and neural is not None:
        return neural_inbetween(a, b, base, t, neural, palette_lock=palette_lock)
    return deterministic_inbetween(a, b, base, t, palette_lock=palette_lock)
