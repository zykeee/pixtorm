"""Local CopyAnim sidecar for the Pixtorm pilot.

Runs the moviepix `copy_animator` checkpoint (trained locally on CC0/CC-BY packs) on one 32x32
character sprite and returns frames in the same artifact layout as `solstice.animate`.
Everything is local/offline. The moviepix package and local checkpoint are optional pilot assets.
"""
from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

import numpy as np
from PIL import Image

from sidecar_common import serve

SUPPORTED_ACTIONS = ("idle", "walk", "run", "slash", "thrust", "spellcast", "shoot", "jump", "emote", "hurt")
DIRECTIONS = ("up", "left", "down", "right")
FRAME_MS = {"idle": 160, "walk": 90, "run": 80, "slash": 90, "thrust": 90, "spellcast": 110,
            "shoot": 90, "jump": 90, "emote": 140, "hurt": 90}
LOOP = {"idle", "walk", "run", "emote"}

_MODEL = {"path": None, "model": None, "state": None, "device": None, "actions": None}


def _log(msg: str) -> None:
    print(f"[copyanim-sidecar] {msg}", file=sys.stderr, flush=True)


def _default_model_path() -> Path:
    env = os.environ.get("PIXTORM_COPYANIM_MODEL", "").strip()
    if env:
        return Path(env).expanduser()
    return Path.home() / ".pixtorm" / "models" / "copyanim" / "copy-anim-packs-v5" / "best.pt"


def _load_moviepix():
    repo = os.environ.get("PIXTORM_COPYANIM_REPO", "").strip()
    if repo:
        src = str(Path(repo) / "src")
        if src not in sys.path:
            sys.path.insert(0, src)
    try:
        import moviepix  # noqa: F401
        from moviepix import actions as A
        from moviepix.train.checkpoint import load_model
    except Exception as exc:  # noqa: BLE001
        raise RuntimeError(
            "CopyAnim trial requires the local moviepix package (set PIXTORM_COPYANIM_REPO or install it)"
        ) from exc
    return A, load_model


def _load_model(path: Path, emit):
    import torch

    A, load_model = _load_moviepix()
    path = path.expanduser()
    if not path.is_file():
        raise RuntimeError(
            f"CopyAnim pilot checkpoint not found: {path} (set PIXTORM_COPYANIM_MODEL)"
        )
    if _MODEL["path"] == str(path) and _MODEL["model"] is not None:
        return _MODEL["model"], _MODEL["device"], A
    device = "mps" if torch.backends.mps.is_available() else "cpu"
    emit({"stage": "Loading CopyAnim", "percent": 8, "message": path.name})
    t0 = time.time()
    model, state = load_model(str(path), device)
    model.eval()
    _MODEL.update({"path": str(path), "model": model, "state": state, "device": device, "actions": A})
    _log(f"loaded {path.name} ({state.get('step')}) on {device} in {time.time() - t0:.2f}s")
    return model, device, A


def _load_sprite(path: Path) -> np.ndarray:
    img = np.asarray(Image.open(path).convert("RGBA")).copy()
    if img.shape[:2] != (32, 32):
        raise ValueError(f"CopyAnim expects a 32x32 sprite, got {img.shape[1]}x{img.shape[0]}")
    img[img[..., 3] < 128] = 0
    img[..., 3] = np.where(img[..., 3] >= 128, 255, 0).astype(np.uint8)
    return img


def _to_uint8(out) -> np.ndarray:
    x = out.detach().float().cpu().clamp(0, 1).movedim(-3, -1).numpy()
    arr = (x * 255).round().astype(np.uint8)
    arr[..., 3] = np.where(x[..., 3] > 0.5, 255, 0).astype(np.uint8)
    arr[arr[..., 3] == 0] = 0
    return arr


def _palette_snap(frames: np.ndarray, source: np.ndarray) -> np.ndarray:
    palette = np.unique(source[source[..., 3] > 127][..., :3], axis=0).astype(np.int32)
    if len(palette) == 0:
        return frames
    out = frames.copy()
    for i in range(out.shape[0]):
        f = out[i]
        m = f[..., 3] > 127
        if not m.any():
            continue
        rgb = f[m][..., :3].astype(np.int32)
        d = ((rgb[:, None, :] - palette[None, :, :]) ** 2).sum(-1)
        f[m, :3] = palette[np.argmin(d, axis=1)].astype(np.uint8)
    return out


def _p_frames_to_palette(frames, scale=6):
    out = []
    for fr in frames:
        rgba = np.asarray(fr, dtype=np.uint8)
        opaque = rgba[..., 3] >= 128
        rgb = rgba[..., :3].repeat(scale, 0).repeat(scale, 1)
        a = opaque.repeat(scale, 0).repeat(scale, 1)
        p = Image.fromarray(rgb, "RGB").quantize(255, dither=Image.Dither.NONE)
        idx = np.array(p, np.uint8) + 1
        idx[~a] = 0
        q = Image.fromarray(idx, "P")
        q.putpalette([0, 0, 0] + p.getpalette()[:255 * 3])
        q.info["transparency"] = 0
        out.append(q)
    return out


def _save_outputs(frames, out_dir: Path, frame_ms: int):
    out_dir.mkdir(parents=True, exist_ok=True)
    frame_paths = []
    for i, fr in enumerate(frames):
        p = out_dir / f"frame_{i:02d}.png"
        Image.fromarray(fr, "RGBA").save(p)
        frame_paths.append(str(p))
    n = len(frames)
    strip = Image.new("RGBA", (n * 192 + (n - 1) * 4, 192), (0, 0, 0, 0))
    for i, fr in enumerate(frames):
        im = Image.fromarray(fr, "RGBA").resize((192, 192), Image.Resampling.NEAREST)
        strip.paste(im, (i * 196, 0))
    strip_path = out_dir / "strip.png"
    strip.save(strip_path)
    gif_frames = _p_frames_to_palette(frames, scale=6)
    gif_path = out_dir / "preview.gif"
    gif_frames[0].save(gif_path, save_all=True, append_images=gif_frames[1:], duration=frame_ms,
                       loop=0, disposal=2, transparency=0, optimize=False)
    return frame_paths, str(strip_path), str(gif_path)


def handle_animate(params: dict, emit) -> dict:
    import torch

    t0 = time.time()
    sprite_path = str(params.get("sprite_path") or "").strip()
    if not sprite_path:
        raise ValueError("sprite_path is required")
    sp = Path(sprite_path).expanduser()
    if not sp.is_file():
        raise ValueError(f"sprite not found: {sp}")
    action = str(params.get("action") or "walk").strip().lower()
    if action not in SUPPORTED_ACTIONS:
        raise ValueError(f"CopyAnim trial supports: {', '.join(SUPPORTED_ACTIONS)} (got {action})")
    direction = str(params.get("direction") or "left").strip().lower()
    if direction not in DIRECTIONS:
        raise ValueError(f"direction must be one of {', '.join(DIRECTIONS)}")
    out_raw = str(params.get("out_dir") or "").strip()
    if not out_raw:
        raise ValueError("out_dir is required")
    out_dir = Path(out_raw).expanduser()
    model_path = Path(str(params.get("model_path") or "")).expanduser() if params.get("model_path") else _default_model_path()
    palette_lock = params.get("palette_lock", True) is not False
    steps = int(params.get("steps") or 1)
    steps = max(1, min(8, steps))
    frame_ms = int(params.get("frame_ms") or FRAME_MS.get(action, 100))
    frame_ms = max(40, min(400, frame_ms))

    model, device, A = _load_model(model_path, emit)
    source = _load_sprite(sp)
    ref = torch.from_numpy(source).movedim(-1, -3).float().unsqueeze(0) / 255.0
    a = A.get(action)
    act = torch.tensor([a.id], device=device)
    dir_t = torch.tensor([DIRECTIONS.index(direction)], device=device)
    n = torch.tensor([a.frames], device=device)

    emit({"stage": "Generating motion", "percent": 35, "message": f"CopyAnim {action}"})
    with torch.no_grad():
        out = model.generate(ref.to(device), act, dir_t, n, steps=steps)
    frames = _to_uint8(out[0])
    if palette_lock:
        frames = _palette_snap(frames, source)

    emit({"stage": "Saving motion", "percent": 90, "message": action})
    frame_paths, strip_path, gif_path = _save_outputs(frames, out_dir, frame_ms)
    elapsed_ms = (time.time() - t0) * 1000.0
    label = "CopyAnim " + action[:1].upper() + action[1:]
    loop = action in LOOP
    _log(f"{action}/{direction} -> {len(frames)} frames in {elapsed_ms:.0f}ms")
    return {
        "frames": frame_paths,
        "frame_count": len(frames),
        "strip_path": strip_path,
        "gif_path": gif_path,
        "sprite_path": str(sp),
        "frame_ms": frame_ms,
        "duration_ms": frame_ms * len(frames),
        "motion": "custom",
        "label": label,
        "custom": True,
        "info": f"{direction}, CopyAnim {action}",
        "mode": "copyanim",
        "loop": loop,
        "experimental": True,
        "palette_lock": palette_lock,
        "timing_ms": round(elapsed_ms, 1),
        "recipe": {
            "id": "copyanim", "strategy": "copyanim", "views": ["front", "side", "back"],
            "transforms": ("copy_animator",), "repaint": "none", "loop": loop,
            "experimental": True, "palette_lock": palette_lock,
        },
        "custom_plan": {
            "id": f"copyanim-{action}", "label": label, "poses": [],
            "sequence": list(range(1, len(frames) + 1)), "frameMs": frame_ms, "loop": loop,
        },
        "copyanim_action": action,
        "copyanim_direction": direction,
        "copyanim_step": steps,
        "copyanim_model": str(model_path),
    }


def handle(method: str, params: dict, emit):
    if method == "copyanim.animate":
        return handle_animate(params, emit)
    if method == "ping":
        return {"ok": True}
    raise ValueError(f"unknown method: {method}")


if __name__ == "__main__":
    serve(handle)
