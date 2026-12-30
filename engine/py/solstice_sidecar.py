#!/usr/bin/env python3
"""Python sidecar for Solstice 62M sprites, motion recipes, turnarounds and expressions.

Runtime is fully offline: local Solstice/Prism weights only, no network calls. Motion recipes live
in motion_recipes.py and share the same frame/strip/GIF artifact layout.
"""
from __future__ import annotations

import json
import os
import re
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
from pack_common import batch_assets, split_batch

TEMPLATE = "pixel art, 32px, <caption>"
WALK_FRAMES = {4, 6, 8}
IDLE_MODES = {"auto", "body", "float", "flame", "liquid", "sway"}
EXPRESSION_EXPERIMENTAL = True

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
        return _text[1], _text[2], _text[3]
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

    @torch.inference_mode()
    def encode_many(prompts: list[str]):
        """Encode several captions in one Prism forward; returns [(cond, uncond), ...]."""
        if not prompts:
            return []
        strings = []
        for prompt in prompts:
            strings.append(TEMPLATE.replace("<caption>", prompt))
            strings.append("")
        batch = tok(strings, padding="max_length", max_length=64, truncation=True, return_tensors="pt").to(device)
        mask = batch.attention_mask.bool()
        hidden, pool = enc(batch.input_ids, batch.attention_mask)
        out = []
        for i in range(len(prompts)):
            cond = (hidden[2 * i:2 * i + 1], mask[2 * i:2 * i + 1], pool[2 * i:2 * i + 1])
            uncond = (hidden[2 * i + 1:2 * i + 2], mask[2 * i + 1:2 * i + 2], pool[2 * i + 1:2 * i + 2])
            out.append((cond, uncond))
        return out

    _text = (str(text_dir), tok, encode, encode_many)
    return tok, encode, encode_many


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


def _get_float(params: dict, key: str, default: float) -> float:
    value = params.get(key)
    if value is None or value == "":
        return default
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _get_int(params: dict, key: str, default: int) -> int:
    value = params.get(key)
    if value is None or value == "":
        return default
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _get_bool(params: dict, key: str, default: bool) -> bool:
    value = params.get(key)
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return bool(value)
    return str(value).strip().lower() not in ("0", "false", "no", "off", "")


def _load_sprite(params: dict) -> np.ndarray:
    sprite_path = Path(str(params.get("sprite_path") or ""))
    if not sprite_path.is_file():
        raise FileNotFoundError(f"sprite not found: {sprite_path}")
    base = np.asarray(Image.open(sprite_path).convert("RGBA"))
    if base.shape[:2] != (32, 32):
        base = np.asarray(Image.fromarray(base, "RGBA").resize((32, 32), Image.Resampling.NEAREST))
    return base


def write_frame_meta(path: Path, *, prompt: str, seed: int, index: int, category: str, view: str,
                     asset_id: str | None = None) -> None:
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
    if asset_id:
        meta["asset_id"] = asset_id
    path.with_suffix(".json").write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")


def _safe_id(raw, fallback: str = "asset") -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", str(raw or "").strip().lower()).strip("-")
    return slug[:40] or fallback


def handle_sprite_generate(params: dict, emit) -> dict:
    from pixelart import idle as sol_idle
    from pixelart.sampling import UNIFORM, native, sample

    prompt = str(params.get("prompt") or "").strip()
    if not prompt:
        raise ValueError("prompt is required")
    n = max(1, min(16, int(params.get("n") or 8)))
    seed = int(params.get("seed") or 0)
    out_raw = str(params.get("out_dir") or "").strip()
    if not out_raw:
        raise ValueError("out_dir is required")
    out_dir = Path(out_raw).expanduser()
    prefix = str(params.get("id_prefix") or "spr")
    category = str(params.get("category") or "character")
    view = str(params.get("view") or "front")
    out_dir.mkdir(parents=True, exist_ok=True)

    t0 = time.time()
    emit({"stage": "Loading model", "percent": 2, "message": "Solstice 62M"})
    backend = get_backend(params, "student")
    _, encode, _ = get_text(params, str(backend.device))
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


def handle_pack_generate(params: dict, emit) -> dict:
    """Generate 4 static candidates for many pack assets in bounded GPU batches.

    Rows from multiple assets are stacked into one Solstice forward pass (real batching,
    not a serial loop) with per-row prompt conditioning and seeded noise. A failed batch is
    split and retried recursively so one bad asset never aborts the rest of the pack.
    """
    from pixelart import idle as sol_idle
    from pixelart.sampling import UNIFORM, native, sample

    raw_assets = params.get("assets")
    if not isinstance(raw_assets, list) or not raw_assets:
        raise ValueError("assets required")
    assets: list[dict] = []
    seen_ids: set[str] = set()
    for raw in raw_assets[:32]:
        if not isinstance(raw, dict):
            continue
        prompt = str(raw.get("prompt") or "").strip()
        if not prompt:
            continue
        asset_id = _safe_id(raw.get("id"), f"asset-{len(assets) + 1}")
        base_id = asset_id
        suffix = 2
        while asset_id in seen_ids:
            asset_id = f"{base_id}-{suffix}"
            suffix += 1
        seen_ids.add(asset_id)
        assets.append({
            "id": asset_id,
            "prompt": prompt,
            "category": str(raw.get("category") or "character"),
            "view": str(raw.get("view") or "front"),
            "index": len(assets),
        })
    if not assets:
        raise ValueError("assets required")

    n = max(1, min(8, _get_int(params, "n", 4)))
    seed = _get_int(params, "seed", 0)
    batch_size = max(1, min(32, _get_int(params, "batch_size", 8)))
    out_raw = str(params.get("out_dir") or "").strip()
    if not out_raw:
        raise ValueError("out_dir is required")
    out_dir = Path(out_raw).expanduser()
    out_dir.mkdir(parents=True, exist_ok=True)
    prefix = _safe_id(params.get("id_prefix"), "pack")

    t0 = time.time()
    emit({"stage": "Loading model", "percent": 2, "message": "Solstice 62M"})
    backend = get_backend(params, "student")
    emit({"stage": "Loading model", "percent": 4, "message": "Solstice Prism 60M"})
    _, _, encode_many = get_text(params, str(backend.device))
    encoded = encode_many([a["prompt"] for a in assets])
    for asset, codes in zip(assets, encoded):
        asset["cond_uncond"] = codes

    sampler = native(backend.sampler)
    steps = backend.steps
    guidance = 4.0
    batches = batch_assets(list(range(len(assets))), n, batch_size)
    total_rows = len(assets) * n
    done_rows = 0
    results_by_index: dict[int, dict] = {}

    def percent_now() -> int:
        return min(96, 6 + int(88 * done_rows / max(1, total_rows)))

    def seeds_for(asset: dict) -> list[int]:
        base = asset["index"] * n
        return [seed + base + c for c in range(n)]

    def emit_asset(asset: dict, status: str, stage: str = "Generating pack") -> None:
        emit({
            "stage": stage,
            "percent": percent_now(),
            "message": f"{asset['id']} {status}",
            "asset_id": asset["id"],
            "asset_status": status,
        })

    def generate_batch(indices: list[int]) -> None:
        nonlocal done_rows
        batch = [assets[i] for i in indices]
        for asset in batch:
            emit_asset(asset, "generating")
        cond_parts: list[list[torch.Tensor]] = [[], [], []]
        uncond_parts: list[list[torch.Tensor]] = [[], [], []]
        rows: list[tuple[dict, int, int]] = []
        for asset in batch:
            cond, uncond = asset["cond_uncond"]
            item_seeds = seeds_for(asset)
            for ci in range(n):
                rows.append((asset, ci, item_seeds[ci]))
                for k in range(3):
                    cond_parts[k].append(cond[k])
                    uncond_parts[k].append(uncond[k])
        cond_batch = tuple(torch.cat(parts, dim=0) for parts in cond_parts)
        uncond_batch = tuple(torch.cat(parts, dim=0) for parts in uncond_parts)
        row_count = len(rows)
        device = backend.device
        row_seeds = [item[2] for item in rows]

        def init_noise(x: torch.Tensor) -> torch.Tensor:
            out = []
            for item_seed in row_seeds:
                generator = torch.Generator(device=device).manual_seed(int(item_seed))
                out.append(torch.randn((1, 4, 32, 32), generator=generator, device=device, dtype=x.dtype))
            return torch.cat(out, dim=0)

        x = sample(
            backend, cond_batch, uncond_batch, steps, guidance, int(row_seeds[0]),
            sampler=sampler, scheduler=UNIFORM, shape=(row_count, 4, 32, 32), init=init_noise,
        )
        sprites = sol_idle.to_rgba(x)
        per_asset: dict[int, list[dict]] = {}
        for (asset, cand_index, item_seed), sprite in zip(rows, sprites):
            sprite_id = f"{prefix}-{asset['index'] + 1:02d}-{cand_index:02d}"
            png_path = out_dir / f"{sprite_id}.png"
            Image.fromarray(sprite, "RGBA").save(png_path)
            write_frame_meta(
                png_path, prompt=asset["prompt"], seed=item_seed, index=cand_index,
                category=asset["category"], view=asset["view"], asset_id=asset["id"],
            )
            per_asset.setdefault(asset["index"], []).append({
                "id": sprite_id,
                "index": cand_index,
                "seed": item_seed,
                "path": str(png_path),
                "width": 32,
                "height": 32,
                "category": asset["category"],
                "view": asset["view"],
            })
        for asset in batch:
            results_by_index[asset["index"]] = {
                "id": asset["id"],
                "status": "done",
                "candidates": per_asset.get(asset["index"], []),
                "error": None,
            }
            done_rows += n
            emit_asset(asset, "done")

    def run_batch(indices: list[int]) -> None:
        nonlocal done_rows
        try:
            generate_batch(indices)
        except Exception as exc:  # noqa: BLE001 - isolate failed assets, keep the rest of the pack
            print(f"[solstice-sidecar] pack batch failed ({len(indices)} assets): {type(exc).__name__}: {exc}",
                  file=sys.stderr, flush=True)
            left, right = split_batch(indices)
            if left is not None and right is not None:
                run_batch(left)
                run_batch(right)
            else:
                asset = assets[indices[0]]
                results_by_index[asset["index"]] = {
                    "id": asset["id"],
                    "status": "error",
                    "candidates": [],
                    "error": f"{type(exc).__name__}: {exc}",
                }
                done_rows += n
                emit_asset(asset, "error")

    for indices in batches:
        run_batch(indices)
    result_assets = []
    for i, asset in enumerate(assets):
        result_assets.append(results_by_index.get(i, {
            "id": asset["id"], "status": "error", "candidates": [], "error": "not generated",
        }))
    elapsed_ms = (time.time() - t0) * 1000.0
    print(
        f"[solstice-sidecar] generated pack {len(assets)} assets x {n} in {elapsed_ms:.0f}ms "
        f"({len(batches)} batches, batch_size {batch_size})",
        file=sys.stderr, flush=True,
    )
    return {
        "assets": result_assets,
        "model": "solstice-62m-pixel-art",
        "timing_ms": round(elapsed_ms, 1),
        "parallel": True,
        "batch_size": batch_size,
        "batches": len(batches),
        "candidates_per_asset": n,
    }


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


def _build_context(params: dict, emit, label: str = "Solstice 62M Regular"):
    from pixelart import idle as sol_idle

    emit({"stage": "Loading model", "percent": 5, "message": label})
    backend = get_backend(params, "teacher")
    _, encode, _ = get_text(params, str(backend.device))
    return sol_idle.Context(backend, encode, backend.steps, 4.0, backend.sampler)


def handle_animate(params: dict, emit) -> dict:
    import motion_recipes as recipes

    motion = str(params.get("motion") or "idle")
    recipe = recipes.get_recipe(motion)
    view, frames = recipes.validate_request(recipe, params)

    base = _load_sprite(params)
    prompt = str(params.get("prompt") or "").strip()
    out_raw = str(params.get("out_dir") or "").strip()
    if not out_raw:
        raise ValueError("out_dir is required")
    out_dir = Path(out_raw).expanduser()

    t0 = time.time()
    ctx = None
    if recipe.needs_model:
        ctx = _build_context(params, emit)
        emit({"stage": "Generating motion", "percent": 20, "message": motion})

    def on_progress(pct: float, message: str = "") -> None:
        percent = 20 + int(68 * max(0.0, min(100.0, pct)) / 100.0)
        emit({"stage": "Generating motion", "percent": percent, "message": message or motion})

    result = recipes.run_motion(recipe, ctx, base, prompt, params, on_progress)
    frame_ms = result.frame_ms if result.frame_ms is not None else recipe.frame_ms
    loop = recipe.loop if result.loop is None else result.loop
    experimental = recipe.experimental if result.experimental is None else result.experimental
    palette_lock = _get_bool(params, "palette_lock", recipe.palette_lock)
    info = result.info
    used_mode = result.mode or info

    emit({"stage": "Saving motion", "percent": 92, "message": motion})
    frame_paths, strip_path, gif_path = save_outputs(result.frames, out_dir, frame_ms=frame_ms)
    elapsed_ms = (time.time() - t0) * 1000.0
    print(f"[solstice-sidecar] {motion} -> {info}, {len(result.frames)} frames in {elapsed_ms:.0f}ms",
          file=sys.stderr, flush=True)
    response = {
        "frames": frame_paths,
        "frame_count": len(result.frames),
        "strip_path": strip_path,
        "gif_path": gif_path,
        "frame_ms": frame_ms,
        "duration_ms": frame_ms * len(result.frames),
        "motion": motion,
        "info": info,
        "mode": used_mode,
        "loop": bool(loop),
        "experimental": bool(experimental),
        "palette_lock": bool(palette_lock),
        "timing_ms": round(elapsed_ms, 1),
        "recipe": {
            "id": recipe.id,
            "strategy": recipe.strategy,
            "views": list(recipe.views),
            "transforms": list(recipe.transforms),
            "repaint": recipe.repaint,
            "loop": bool(loop),
            "experimental": bool(experimental),
            "palette_lock": bool(palette_lock),
        },
    }
    response.update(result.meta)
    return response


def handle_turnaround(params: dict, emit) -> dict:
    from pixelart import turnaround as ta

    import recipe_ops as ops

    prompt = str(params.get("prompt") or "").strip()
    if not prompt:
        raise ValueError("prompt is required for turnaround")
    out_raw = str(params.get("out_dir") or "").strip()
    if not out_raw:
        raise ValueError("out_dir is required")
    out_dir = Path(out_raw).expanduser()
    base = _load_sprite(params)
    views_raw = params.get("views")
    if isinstance(views_raw, (list, tuple)):
        views_text = ",".join(str(v) for v in views_raw)
    elif isinstance(views_raw, str) and views_raw.strip():
        views_text = views_raw
    else:
        views_text = ",".join(ta.ORDER)
    picked = ta.parse_views(views_text)
    reroll = str(params.get("reroll") or "")
    ta.parse_rerolls(reroll)
    mirror = _get_bool(params, "mirror", True)
    window_end = _get_float(params, "window_end", 0.6)
    seed = _get_int(params, "seed", 0)
    frame_ms = max(40, min(5000, _get_int(params, "frame_ms", 350)))

    t0 = time.time()
    ctx = _build_context(params, emit)
    emit({"stage": "Generating views", "percent": 10, "message": ", ".join(picked)})

    def on_progress(i: int, total: int) -> None:
        percent = 10 + int(78 * i / max(1, total))
        emit({"stage": "Generating views", "percent": percent, "message": ", ".join(picked)})

    frames_by_view, picked = ops.turnaround_views(
        ctx, base, prompt, picked, seed, window_end=window_end, mirror=mirror,
        reroll=reroll, progress=on_progress,
    )
    frames = [frames_by_view[v] for v in picked]
    info = ", ".join(picked)

    emit({"stage": "Saving motion", "percent": 92, "message": "turnaround"})
    frame_paths, strip_path, gif_path = save_outputs(frames, out_dir, frame_ms=frame_ms)
    elapsed_ms = (time.time() - t0) * 1000.0
    print(f"[solstice-sidecar] turnaround -> {info}, {len(frames)} views in {elapsed_ms:.0f}ms",
          file=sys.stderr, flush=True)
    return {
        "frames": frame_paths,
        "frame_count": len(frames),
        "strip_path": strip_path,
        "gif_path": gif_path,
        "frame_ms": frame_ms,
        "duration_ms": frame_ms * len(frames),
        "motion": "turnaround",
        "info": info,
        "mode": "turnaround",
        "loop": True,
        "experimental": False,
        "palette_lock": False,
        "timing_ms": round(elapsed_ms, 1),
        "views": list(picked),
        "labels": info,
        "recipe": {
            "id": "turnaround",
            "strategy": "turnaround",
            "views": list(picked),
            "window_end": window_end,
            "mirror": bool(mirror),
            "loop": True,
            "experimental": False,
            "palette_lock": False,
        },
    }


def handle_expression(params: dict, emit) -> dict:
    from pixelart import expressions as ex

    import recipe_ops as ops

    prompt = str(params.get("prompt") or "").strip()
    if not prompt:
        raise ValueError("prompt is required for expression")
    out_raw = str(params.get("out_dir") or "").strip()
    if not out_raw:
        raise ValueError("out_dir is required")
    out_dir = Path(out_raw).expanduser()
    base = _load_sprite(params)
    raw = params.get("expressions")
    if isinstance(raw, (list, tuple)):
        parts = [str(v) for v in raw]
    else:
        parts = str(raw or "happy,sad,angry,surprised").split(",")
    names = []
    for part in parts:
        name = " ".join(part.strip().lower().split())
        if not name:
            continue
        if name not in ex.EXPRESSIONS:
            raise ValueError(
                f"unknown expression '{name}'; use {', '.join(e for e in ex.EXPRESSIONS if e != 'neutral')}"
            )
        if name == "neutral":
            raise ValueError("expression sheet draws non-neutral expressions; the source sprite is the neutral frame")
        if name not in names:
            names.append(name)
    if not names:
        raise ValueError("expressions needs at least one expression")
    method = str(params.get("method") or "reference").strip().lower()
    if method not in ex.METHODS:
        raise ValueError(f"expression method must be one of {', '.join(ex.METHODS)}")
    head = _get_float(params, "head_fraction", 0.0)
    threshold = params.get("threshold")
    threshold = float(threshold) if threshold not in (None, "") else None
    snap = _get_bool(params, "palette_snap", _get_bool(params, "palette_lock", True))
    seed = _get_int(params, "seed", 0)
    frame_ms = max(40, min(5000, _get_int(params, "frame_ms", 350)))

    t0 = time.time()
    ctx = _build_context(params, emit)
    emit({"stage": "Generating expressions", "percent": 10, "message": ", ".join(names)})

    def on_progress(i: int, total: int) -> None:
        percent = 10 + int(78 * i / max(1, total))
        emit({"stage": "Generating expressions", "percent": percent, "message": ", ".join(names)})

    out = ops.expression_sheet(
        ctx, base, prompt, names, seed, method=method, head=head, threshold=threshold,
        snap=snap, progress=on_progress,
    )
    frames = [frame for frame in out["frames"]]
    info = ", ".join(names)

    emit({"stage": "Saving motion", "percent": 92, "message": "expression"})
    frame_paths, strip_path, gif_path = save_outputs(frames, out_dir, frame_ms=frame_ms)
    elapsed_ms = (time.time() - t0) * 1000.0
    print(f"[solstice-sidecar] expression -> {info}, {len(frames)} frames in {elapsed_ms:.0f}ms",
          file=sys.stderr, flush=True)
    face = np.asarray(out.get("face", np.zeros((32, 32), bool)), bool)
    return {
        "frames": frame_paths,
        "frame_count": len(frames),
        "strip_path": strip_path,
        "gif_path": gif_path,
        "frame_ms": frame_ms,
        "duration_ms": frame_ms * len(frames),
        "motion": "expression",
        "info": info,
        "mode": "expression",
        "loop": True,
        "experimental": EXPRESSION_EXPERIMENTAL,
        "palette_lock": bool(snap),
        "timing_ms": round(elapsed_ms, 1),
        "expressions": list(names),
        "face_pixels": int(face.sum()),
        "recipe": {
            "id": "expression",
            "strategy": "expression_sheet",
            "expressions": list(names),
            "method": method,
            "head_fraction": head,
            "loop": True,
            "experimental": EXPRESSION_EXPERIMENTAL,
            "palette_lock": bool(snap),
        },
    }


def handle(method: str, params: dict, emit):
    if method == "sprite.generate":
        return handle_sprite_generate(params, emit)
    if method == "pack.generate":
        return handle_pack_generate(params, emit)
    if method == "solstice.animate":
        return handle_animate(params, emit)
    if method == "solstice.turnaround":
        return handle_turnaround(params, emit)
    if method == "solstice.expression":
        return handle_expression(params, emit)
    if method == "ping":
        return {"ok": True}
    raise ValueError(f"unknown method: {method}")


if __name__ == "__main__":
    serve(handle)
