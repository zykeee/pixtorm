#!/usr/bin/env python3
"""Python sidecar for Solstice 62M sprites and animations (walk/hop/idle/static)."""
from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "vendor" / "solstice_nodes"))
sys.path.insert(0, str(HERE))

import numpy as np
import torch
from PIL import Image

from sidecar_common import serve

TEMPLATE = "pixel art, 32px, <caption>"
WALK_FRAMES = {4, 6, 8}
IDLE_MODES = {"auto", "body", "float", "flame", "liquid", "sway"}

_text = None
_models: dict[str, object] = {}


def pick_device() -> str:
    override = os.environ.get("PIXTORM_SOLSTICE_DEVICE")
    if override:
        return override
    if torch.cuda.is_available():
        return "cuda"
    if getattr(torch.backends, "mps", None) is not None and torch.backends.mps.is_available():
        return "mps"
    return "cpu"


def model_file(model_dir: Path, role: str) -> Path:
    base = model_dir / "pytorch" / "d62-1211" / "bf16"
    name = "teacher.safetensors" if role == "teacher" else "student-20-step.safetensors"
    path = base / name
    if not path.is_file():
        raise FileNotFoundError(f"Solstice weight missing: {path}")
    return path


def resolve_model_dir(params: dict) -> Path:
    hint = params.get("model_dir")
    if hint:
        p = Path(str(hint)).expanduser()
        if p.is_dir():
            return p
    env = os.environ.get("PIXTORM_SOLSTICE_MODEL")
    if env and Path(env).is_dir():
        return Path(env)
    raise FileNotFoundError("Solstice model directory is not configured; install Solstice 62M from Models first")


def resolve_text_dir(params: dict) -> Path:
    hint = params.get("text_dir")
    if hint:
        p = Path(str(hint)).expanduser()
        if (p / "config.json").is_file() and (p / "model.safetensors").is_file():
            return p
    env = os.environ.get("PIXTORM_SOLSTICE_TEXT")
    if env and (Path(env) / "config.json").is_file():
        return Path(env)
    raise FileNotFoundError("Solstice Prism 60M text encoder is not installed")


def get_text(params: dict, device: str):
    global _text
    text_dir = resolve_text_dir(params)
    if _text is not None and _text[0] == str(text_dir):
        return _text[1], _text[2]
    from transformers import AutoTokenizer
    from pixelart.prism import Prism

    tok = AutoTokenizer.from_pretrained(str(text_dir), local_files_only=True, trust_remote_code=False)
    tok.padding_side = "right"
    enc = Prism.from_pretrained(text_dir, torch.float32).to(device).eval().requires_grad_(False)

    @torch.inference_mode()
    def encode(prompt: str):
        strings = [TEMPLATE.replace("<caption>", prompt), ""]
        batch = tok(strings, padding="max_length", max_length=64, truncation=True, return_tensors="pt").to(device)
        mask = batch.attention_mask.bool()
        hidden, pool = enc(batch.input_ids, batch.attention_mask)
        cond = (hidden[0:1], mask[0:1], pool[0:1])
        uncond = (hidden[1:2], mask[1:2], pool[1:2])
        return cond, uncond

    _text = (str(text_dir), tok, encode)
    return tok, encode


def get_backend(params: dict, role: str):
    device = pick_device()
    model_dir = resolve_model_dir(params)
    key = f"{role}:{model_dir}:{device}"
    if key not in _models:
        from pixelart.backend import Native

        t0 = time.time()
        backend = Native("Solstice", model_file(model_dir, role), device)
        _models[key] = backend
        print(f"[solstice-sidecar] loaded {role} ({device}) in {time.time() - t0:.2f}s", file=sys.stderr, flush=True)
    return _models[key]


def write_frame_meta(path: Path, *, prompt: str, seed: int, index: int, category: str, view: str) -> None:
    meta = {
        "id": path.stem,
        "prompt": prompt,
        "seed": seed,
        "index": index,
        "width": 32,
        "height": 32,
        "model": "solstice-62m-pixel-art",
        "category": category,
        "view": view,
    }
    path.with_suffix(".json").write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")


def handle_sprite_generate(params: dict, emit) -> dict:
    from pixelart import idle as sol_idle
    from pixelart.sampling import UNIFORM, native, sample

    prompt = str(params.get("prompt") or "").strip()
    if not prompt:
        raise ValueError("prompt is required")
    n = max(1, min(16, int(params.get("n") or 8)))
    seed = int(params.get("seed") or 0)
    out_dir = Path(str(params.get("out_dir") or "")).expanduser()
    if not str(out_dir):
        raise ValueError("out_dir is required")
    prefix = str(params.get("id_prefix") or "spr")
    category = str(params.get("category") or "character")
    view = str(params.get("view") or "front")
    out_dir.mkdir(parents=True, exist_ok=True)

    t0 = time.time()
    emit({"stage": "Loading model", "percent": 2, "message": "Solstice 62M"})
    backend = get_backend(params, "student")
    _, encode = get_text(params, str(backend.device))
    emit({"stage": "Loading model", "percent": 5, "message": "Solstice Prism 60M"})
    cond, uncond = encode(prompt)
    sampler = native(backend.sampler)
    steps = backend.steps
    guidance = 4.0
    candidates = []
    for index in range(n):
        item_seed = seed + index
        emit({"stage": "Generating candidates", "percent": int(5 + 92 * index / n), "message": f"{index + 1}/{n}"})
        x = sample(backend, cond, uncond, steps, guidance, item_seed, sampler=sampler, scheduler=UNIFORM)
        sprite = sol_idle.to_rgba(x)[0]
        sprite_id = f"{prefix}-{index:02d}"
        png_path = out_dir / f"{sprite_id}.png"
        Image.fromarray(sprite, "RGBA").save(png_path)
        write_frame_meta(png_path, prompt=prompt, seed=item_seed, index=index, category=category, view=view)
        candidates.append({
            "id": sprite_id,
            "index": index,
            "seed": item_seed,
            "path": str(png_path),
            "width": 32,
            "height": 32,
            "category": category,
            "view": view,
        })
    elapsed_ms = (time.time() - t0) * 1000.0
    print(f"[solstice-sidecar] generated {n} sprites in {elapsed_ms:.0f}ms", file=sys.stderr, flush=True)
    return {"candidates": candidates, "model": "solstice-62m-pixel-art", "timing_ms": round(elapsed_ms, 1)}


def p_frames_to_palette(frames, scale=6):
    """RGBA frames -> palette images (index 0 transparent), nearest upscaled."""
    out = []
    for fr in frames:
        rgba = np.asarray(fr, dtype=np.uint8)
        opaque = rgba[..., 3] >= 128
        rgb = rgba[..., :3]
        rgb = rgb.repeat(scale, 0).repeat(scale, 1)
        a = opaque.repeat(scale, 0).repeat(scale, 1)
        p = Image.fromarray(rgb, "RGB").quantize(255, dither=Image.Dither.NONE)
        idx = np.array(p, np.uint8) + 1
        idx[~a] = 0
        q = Image.fromarray(idx, "P")
        q.putpalette([0, 0, 0] + p.getpalette()[:255 * 3])
        q.info["transparency"] = 0
        out.append(q)
    return out


def save_outputs(frames, out_dir: Path, frame_ms: int = 120):
    out_dir.mkdir(parents=True, exist_ok=True)
    frame_paths = []
    for i, fr in enumerate(frames):
        p = out_dir / f"frame_{i:02d}.png"
        Image.fromarray(fr, "RGBA").save(p)
        frame_paths.append(str(p))
    # 192px strip with 4px transparent gap (matches Pixtorm FRAME_SIZE/STRIDE)
    n = len(frames)
    strip = Image.new("RGBA", (n * 192 + (n - 1) * 4, 192), (0, 0, 0, 0))
    for i, fr in enumerate(frames):
        im = Image.fromarray(fr, "RGBA").resize((192, 192), Image.Resampling.NEAREST)
        strip.paste(im, (i * 196, 0))
    strip_path = out_dir / "strip.png"
    strip.save(strip_path)
    gif_frames = p_frames_to_palette(frames, scale=6)
    gif_path = out_dir / "preview.gif"
    gif_frames[0].save(
        gif_path, save_all=True, append_images=gif_frames[1:],
        duration=frame_ms, loop=0, disposal=2, transparency=0, optimize=False,
    )
    return frame_paths, str(strip_path), str(gif_path)


def handle_animate(params: dict, emit) -> dict:
    from pixelart import idle as sol_idle
    from pixelart import walk as sol_walk

    sprite_path = Path(str(params.get("sprite_path") or ""))
    if not sprite_path.is_file():
        raise FileNotFoundError(f"sprite not found: {sprite_path}")
    prompt = str(params.get("prompt") or "").strip()
    motion = str(params.get("motion") or "idle")
    view = str(params.get("view") or "front")
    if view not in ("front", "side", "back"):
        view = "auto"
    seed = int(params.get("seed") or 0)
    out_dir = Path(str(params.get("out_dir") or "")).expanduser()
    if not str(out_dir):
        raise ValueError("out_dir is required")

    base = np.asarray(Image.open(sprite_path).convert("RGBA"))
    if base.shape[:2] != (32, 32):
        base = np.asarray(Image.fromarray(base, "RGBA").resize((32, 32), Image.Resampling.NEAREST))

    t0 = time.time()
    frame_ms = 120
    if motion == "static":
        frames = [base]
        info = "static"
        used_mode = "static"
    else:
        emit({"stage": "Loading model", "percent": 5, "message": "Solstice 62M Regular"})
        backend = get_backend(params, "teacher")
        _, encode = get_text(params, str(backend.device))
        ctx = sol_idle.Context(backend, encode, backend.steps, 4.0, backend.sampler)
        emit({"stage": "Generating motion", "percent": 20, "message": motion})
        if motion in ("walk", "hop"):
            frames_n = int(params.get("frames") or (6 if motion == "walk" else 4))
            if frames_n not in WALK_FRAMES:
                frames_n = min(WALK_FRAMES, key=lambda x: abs(x - frames_n))
            kind = "hop" if motion == "hop" else str(params.get("kind") or "auto")
            if kind not in ("auto", "biped", "quadruped", "hop"):
                kind = "auto"
            method = str(params.get("method") or "shear")
            if method not in ("shear", "redraw"):
                method = "shear"
            facing = "left" if params.get("facing") == "left" else "right"

            def on_progress(done: int, total: int) -> None:
                pct = 20 + int(70 * done / max(1, total))
                emit({"stage": "Generating motion", "percent": pct, "message": f"Leg redraw {done}/{total}"})

            frames, info = sol_walk.walk(
                ctx, base, prompt, view=view, kind=kind, frames=frames_n, seed=seed,
                method=method, repair=0.35, window_end=0.6, facing=facing, palette_lock=True,
                progress=on_progress if method == "redraw" else None,
            )
            used_mode = info
        elif motion == "idle":
            frames_n = int(params.get("frames") or 4)
            if frames_n not in (2, 3, 4):
                frames_n = 4
            mode = str(params.get("idle_mode") or "auto")
            if mode not in IDLE_MODES:
                mode = "auto"
            g, check = sol_idle.blink_settings(backend, 4.0, 0.0, "auto")
            frames, used = sol_idle.animate(
                ctx, base, prompt, mode=mode, seed=seed, frames=frames_n, repair=0.2,
                palette_lock=True, blink_guidance=g, blink_check=check,
            )
            info = used
            used_mode = used
        else:
            raise ValueError(f"unsupported motion: {motion}")

    emit({"stage": "Saving motion", "percent": 92, "message": motion})
    frame_paths, strip_path, gif_path = save_outputs(frames, out_dir, frame_ms=frame_ms)
    elapsed_ms = (time.time() - t0) * 1000.0
    print(f"[solstice-sidecar] {motion} -> {info}, {len(frames)} frames in {elapsed_ms:.0f}ms", file=sys.stderr, flush=True)
    return {
        "frames": frame_paths,
        "frame_count": len(frames),
        "strip_path": strip_path,
        "gif_path": gif_path,
        "frame_ms": frame_ms,
        "duration_ms": frame_ms * len(frames),
        "motion": motion,
        "info": info,
        "mode": used_mode,
        "timing_ms": round(elapsed_ms, 1),
    }


def handle(method: str, params: dict, emit):
    if method == "sprite.generate":
        return handle_sprite_generate(params, emit)
    if method == "solstice.animate":
        return handle_animate(params, emit)
    if method == "ping":
        return {"ok": True}
    raise ValueError(f"unknown method: {method}")


if __name__ == "__main__":
    serve(handle)
