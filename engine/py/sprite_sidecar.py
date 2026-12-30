#!/usr/bin/env python3
"""Python model adapter: text prompt -> sprite PNGs via the configured sprite model.

Run with the torch/transformers environment. Speaks the sidecar JSON-line protocol
on stdin/stdout; all logs go to stderr. Model weights stay loaded between requests.
"""
from __future__ import annotations

import glob
import json
import os
import sys
import time
from pathlib import Path

import numpy as np
import torch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "vendor"))

from sidecar_common import serve  # noqa: E402

SPRITE_MODEL_GLOB = "models--ihor-umanets--pixelsprite-canvas-v3/snapshots/*"
TEXT_MODEL_GLOBS = (
    "models--sentence-transformers--paraphrase-multilingual-MiniLM-L12-v2/snapshots/*",
    "models--sentence-transformers--paraphrase-multilingual-multilingual-MiniLM-L12-v2/snapshots/*",
)


def _hf_cache_root() -> Path:
    if os.environ.get("HF_HOME"):
        return Path(os.environ["HF_HOME"]).expanduser() / "hub"
    return Path.home() / ".cache" / "huggingface" / "hub"


def _valid_model_dir(path: Path, files: tuple[str, ...]) -> bool:
    return path.is_dir() and all((path / f).exists() for f in files)


def resolve_sprite_model() -> Path:
    candidates: list[Path] = []
    if os.environ.get("PIXTORM_SPRITE_MODEL_DIR"):
        candidates.append(Path(os.environ["PIXTORM_SPRITE_MODEL_DIR"]).expanduser())
    cache = _hf_cache_root()
    candidates += [Path(p) for p in sorted(glob.glob(str(cache / SPRITE_MODEL_GLOB)))]
    for path in candidates:
        if _valid_model_dir(path, ("config.json", "model.safetensors", "palette.json")):
            return path
    raise FileNotFoundError(
        "sprite model weights not found; set PIXTORM_SPRITE_MODEL_DIR "
        "or download the model from the Models page"
    )


def resolve_text_model() -> Path:
    candidates: list[Path] = []
    if os.environ.get("PIXTORM_SPRITE_TEXT_DIR"):
        candidates.append(Path(os.environ["PIXTORM_SPRITE_TEXT_DIR"]).expanduser())
    cache = _hf_cache_root()
    for pattern in TEXT_MODEL_GLOBS:
        candidates += [Path(p) for p in sorted(glob.glob(str(cache / pattern)))]
    for path in candidates:
        if _valid_model_dir(path, ("config.json", "model.safetensors", "tokenizer_config.json")):
            return path
    raise FileNotFoundError(
        "MiniLM text encoder weights not found; set PIXTORM_SPRITE_TEXT_DIR "
        "or download sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
    )


class LocalTextEncoder:
    """Offline MiniLM encoder producing the same L2-normalised mean-pooled vectors as sentence-transformers."""

    def __init__(self, model_dir: Path, device: str):
        from transformers import AutoModel, AutoTokenizer

        self.tokenizer = AutoTokenizer.from_pretrained(str(model_dir), local_files_only=True)
        self.model = AutoModel.from_pretrained(str(model_dir), local_files_only=True).to(device).eval()
        self.device = device

    @torch.no_grad()
    def __call__(self, texts: list[str], batch_size: int = 256) -> torch.Tensor:
        vectors: list[np.ndarray] = []
        for start in range(0, len(texts), batch_size):
            batch = texts[start:start + batch_size]
            enc = self.tokenizer(
                batch, padding=True, truncation=True, max_length=128, return_tensors="pt"
            ).to(self.device)
            out = self.model(**enc)
            token_emb = out.last_hidden_state
            mask = enc["attention_mask"].unsqueeze(-1).float()
            pooled = (token_emb * mask).sum(dim=1) / mask.sum(dim=1).clamp(min=1e-9)
            pooled = torch.nn.functional.normalize(pooled, p=2, dim=1)
            vectors.append(pooled.cpu().numpy())
        return torch.as_tensor(np.concatenate(vectors, axis=0).astype(np.float32))


def pick_device() -> str:
    override = os.environ.get("PIXTORM_SPRITE_DEVICE")
    if override:
        return override
    if torch.cuda.is_available():
        return "cuda"
    if getattr(torch.backends, "mps", None) is not None and torch.backends.mps.is_available():
        return "mps"
    return "cpu"


_pipeline = None
_device = "cpu"
_loaded_model_dir = ""
_loaded_text_dir = ""


def resolve_model_path(hint) -> Path:
    if hint:
        path = Path(str(hint)).expanduser()
        if _valid_model_dir(path, ("config.json", "model.safetensors", "palette.json")):
            return path
    return resolve_sprite_model()


def resolve_text_path(hint) -> Path:
    if hint:
        path = Path(str(hint)).expanduser()
        if _valid_model_dir(path, ("config.json", "model.safetensors", "tokenizer_config.json")):
            return path
    return resolve_text_model()


def load_pipeline(model_hint=None, text_hint=None):
    global _pipeline, _device, _loaded_model_dir, _loaded_text_dir
    model_dir = resolve_model_path(model_hint)
    text_dir = resolve_text_path(text_hint)
    if _pipeline is not None and _loaded_model_dir == str(model_dir) and _loaded_text_dir == str(text_dir):
        return _pipeline
    from safetensors.torch import load_file
    from pixelsprite.model import CanvasConfig, CanvasGPT2
    from pixelsprite.pipeline import SpritePipeline

    device = pick_device()
    t0 = time.time()
    config = json.loads((model_dir / "config.json").read_text(encoding="utf-8"))
    model = CanvasGPT2(CanvasConfig.from_dict(config["model"]))
    model.load_state_dict(load_file(str(model_dir / "model.safetensors")))
    model.to(device).eval()
    palette = np.asarray(json.loads((model_dir / "palette.json").read_text(encoding="utf-8"))["colors"], dtype=np.uint8)
    pipeline = SpritePipeline(model, palette, config, device)
    pipeline.encoder = LocalTextEncoder(text_dir, device)
    _pipeline, _device = pipeline, device
    _loaded_model_dir, _loaded_text_dir = str(model_dir), str(text_dir)
    print(f"[sprite-sidecar] loaded {model_dir.name} ({device}) in {time.time() - t0:.2f}s", file=sys.stderr, flush=True)
    return pipeline


BG_WORDS = ("background", "backdrop", "tile", "seamless", "terrain", "floor", "wall", "landscape", "scene", "ground", "platform", "map")
CHAR_WORDS = ("character", "knight", "warrior", "mage", "wizard", "skeleton", "pirate", "imp", "hero", "heroine", "girl", "boy", "man", "woman", "person", "robot", "archer", "rogue", "monk", "witch", "king", "queen", "soldier", "guard", "villager", "slime", "goblin", "orc", "elf", "dwarf", "fighter", "thief", "assassin", "paladin", "cleric", "bard", "ranger", "demon", "angel", "creature", "monster", "animal", "cat", "dog", "fox", "wolf", "knight")
ITEM_WORDS = ("item", "chest", "potion", "bottle", "sword", "shield", "coin", "key", "gem", "crystal", "book", "scroll", "weapon", "armor", "helmet", "ring", "amulet", "bag", "box", "crate", "barrel", "torch", "lamp", "flower", "tree", "rock", "stone", "mushroom", "fruit", "food", "orb", "staff", "wand", "bow", "arrow", "potion", "skull", "bone", "clover", "bell", "crown", "boot", "glove", "cloak", "cape", "table", "chair", "door", "fence", "sign", "lever", "button")


def infer_category_view(prompt: str) -> tuple[str, str]:
    p = prompt.lower()
    has = lambda words: any(w in p for w in words)
    if has(BG_WORDS):
        category = "background"
    elif has(CHAR_WORDS):
        category = "character"
    elif has(ITEM_WORDS):
        category = "item"
    else:
        category = "character"

    if "top-down" in p or "top down" in p or "bird's eye" in p or "birdseye" in p or "overhead view" in p:
        view = "top-down"
    elif "back view" in p or "back-view" in p or "from behind" in p or "rear view" in p:
        view = "back"
    elif "side view" in p or "side-view" in p or "profile" in p or "facing left" in p or "facing right" in p or "side facing" in p:
        view = "side"
    elif "three-quarter" in p or "three quarter" in p:
        view = "front"
    else:
        view = "front"

    if category == "background":
        if any(w in p for w in ("side-scroll", "side scroll", "side-scrolling", "platformer", "platform")):
            view = "side-scroll"
        elif view == "front":
            view = "top-down"
    if category == "item" and view == "front":
        if "side" in p:
            view = "side"
    return category, view


def _safe_id(raw, fallback: str = "asset") -> str:
    import re
    slug = re.sub(r"[^a-z0-9]+", "-", str(raw or "").strip().lower()).strip("-")
    return slug[:40] or fallback


def _pack_progress(emit, stage: str, percent: int, message: str, asset_id: str | None = None,
                   status: str | None = None) -> None:
    payload = {"stage": stage, "percent": percent, "message": message}
    if asset_id:
        payload["asset_id"] = asset_id
    if status:
        payload["asset_status"] = status
    emit(payload)


def handle_pack_generate(params: dict, emit) -> dict:
    """Sprite Canvas fallback for pack generation (sequential; Solstice is the batched path)."""
    from PIL import Image

    raw_assets = params.get("assets")
    if not isinstance(raw_assets, list) or not raw_assets:
        raise ValueError("assets required")
    assets: list[dict] = []
    seen: set[str] = set()
    for raw in raw_assets[:32]:
        if not isinstance(raw, dict):
            continue
        prompt = str(raw.get("prompt") or "").strip()
        if not prompt:
            continue
        asset_id = _safe_id(raw.get("id"), f"asset-{len(assets) + 1}")
        base_id = asset_id
        suffix = 2
        while asset_id in seen:
            asset_id = f"{base_id}-{suffix}"
            suffix += 1
        seen.add(asset_id)
        category, view = infer_category_view(prompt)
        explicit_cat = str(raw.get("category") or "").strip().lower()
        explicit_view = str(raw.get("view") or "").strip().lower()
        if explicit_cat in ("character", "item", "scene", "background"):
            category = explicit_cat
        if explicit_view in ("front", "side", "back", "top-down", "side-scroll"):
            view = explicit_view
        assets.append({"id": asset_id, "prompt": prompt, "category": category, "view": view})
    if not assets:
        raise ValueError("assets required")
    n = max(1, min(8, int(params.get("n") or 4)))
    seed = int(params.get("seed") or 0)
    out_raw = str(params.get("out_dir") or "").strip()
    if not out_raw:
        raise ValueError("out_dir is required")
    out_dir = Path(out_raw).expanduser()
    out_dir.mkdir(parents=True, exist_ok=True)
    prefix = _safe_id(params.get("id_prefix"), "pack")

    t0 = time.time()
    emit({"stage": "Loading model", "percent": 2, "message": "Sprite Canvas v3"})
    pipeline = load_pipeline(params.get("model_dir"), params.get("text_dir"))
    results = []
    total = len(assets)
    for index, asset in enumerate(assets):
        base_pct = 5 + int(88 * index / max(1, total))
        _pack_progress(emit, "Generating pack", base_pct, asset["id"], asset["id"], "generating")
        try:
            item_seed = seed + index * n
            last_step_pct = -100

            def on_progress(fraction: float, _asset_id: str = asset["id"]) -> None:
                nonlocal last_step_pct
                if fraction < 1.0 and fraction * 100 < last_step_pct + 4:
                    return
                pct = base_pct + int(88 / max(1, total) * max(0.0, min(1.0, fraction)))
                last_step_pct = fraction * 100
                _pack_progress(emit, "Generating pack", min(94, pct), _asset_id, _asset_id, "generating")

            gen = pipeline.generate(asset["prompt"], n=n, size=32, seed=item_seed, progress=on_progress)
            candidates = []
            for cand_index, sprite in enumerate(gen.sprites):
                sprite_id = f"{prefix}-{index + 1:02d}-{cand_index:02d}"
                png_path = out_dir / f"{sprite_id}.png"
                Image.fromarray(sprite, "RGBA").save(png_path)
                cand_seed = item_seed + cand_index
                (out_dir / f"{sprite_id}.json").write_text(
                    json.dumps({
                        "id": sprite_id,
                        "prompt": asset["prompt"],
                        "seed": cand_seed,
                        "index": cand_index,
                        "width": 32,
                        "height": 32,
                        "model": "pixelsprite-canvas-v3",
                        "category": asset["category"],
                        "view": asset["view"],
                        "asset_id": asset["id"],
                    }, ensure_ascii=False),
                    encoding="utf-8",
                )
                candidates.append({
                    "id": sprite_id,
                    "index": cand_index,
                    "seed": cand_seed,
                    "path": str(png_path),
                    "width": 32,
                    "height": 32,
                    "category": asset["category"],
                    "view": asset["view"],
                })
            results.append({"id": asset["id"], "status": "done", "candidates": candidates, "error": None})
            _pack_progress(emit, "Generating pack", min(96, base_pct + int(88 / max(1, total))),
                           asset["id"], asset["id"], "done")
        except Exception as exc:  # noqa: BLE001 - keep partial pack results
            results.append({
                "id": asset["id"],
                "status": "error",
                "candidates": [],
                "error": f"{type(exc).__name__}: {exc}",
            })
            _pack_progress(emit, "Generating pack", base_pct, asset["id"], asset["id"], "error")
    elapsed_ms = (time.time() - t0) * 1000.0
    print(
        f"[sprite-sidecar] generated pack {len(assets)} assets x {n} in {elapsed_ms:.0f}ms (sequential)",
        file=sys.stderr, flush=True,
    )
    return {
        "assets": results,
        "model": "pixelsprite-canvas-v3",
        "timing_ms": round(elapsed_ms, 1),
        "parallel": False,
        "batch_size": 1,
        "batches": len(assets),
        "candidates_per_asset": n,
    }


def handle_sprite_generate(params: dict, emit) -> dict:
    from PIL import Image

    prompt = str(params.get("prompt") or "").strip()
    if not prompt:
        raise ValueError("prompt is required")
    n = max(1, min(16, int(params.get("n") or 8)))
    seed = int(params.get("seed") or 0)
    out_dir = Path(str(params.get("out_dir") or "")).expanduser()
    if not str(out_dir):
        raise ValueError("out_dir is required")
    prefix = str(params.get("id_prefix") or "spr")
    out_dir.mkdir(parents=True, exist_ok=True)

    t0 = time.time()
    model_hint = params.get("model_dir")
    text_hint = params.get("text_dir")
    target = resolve_model_path(model_hint)
    need_load = _pipeline is None or _loaded_model_dir != str(target)
    if need_load:
        emit({"stage": "Loading model", "percent": 2, "message": target.name})
    pipeline = load_pipeline(model_hint, text_hint)
    if need_load:
        emit({"stage": "Loading model", "percent": 4, "message": target.name})

    def on_progress(fraction: float) -> None:
        pct = int(round(5 + 90 * max(0.0, min(1.0, fraction))))
        emit({"stage": "Generating candidates", "percent": min(95, pct), "message": f"{n} sprites"})

    gen = pipeline.generate(prompt, n=n, size=32, seed=seed, progress=on_progress)
    load_seconds = time.time() - t0
    emit({"stage": "Generating candidates", "percent": 97, "message": "saving sprites"})

    category, view = infer_category_view(prompt)
    explicit_cat = str(params.get("category") or "").strip().lower()
    explicit_view = str(params.get("view") or "").strip().lower()
    if explicit_cat in ("character", "item", "scene", "background"):
        category = explicit_cat
    if explicit_view in ("front", "side", "back", "top-down", "side-scroll"):
        view = explicit_view
    candidates = []
    for index, sprite in enumerate(gen.sprites):
        sprite_id = f"{prefix}-{index:02d}"
        png_path = out_dir / f"{sprite_id}.png"
        Image.fromarray(sprite, "RGBA").save(png_path)
        (out_dir / f"{sprite_id}.json").write_text(
            json.dumps(
                {
                    "id": sprite_id,
                    "prompt": prompt,
                    "seed": seed,
                    "index": index,
                    "width": 32,
                    "height": 32,
                    "model": "pixelsprite-canvas-v3",
                    "category": category,
                    "view": view,
                },
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
        candidates.append(
            {
                "id": sprite_id,
                "index": index,
                "seed": seed,
                "path": str(png_path),
                "width": 32,
                "height": 32,
                "category": category,
                "view": view,
            }
        )
    elapsed_ms = (time.time() - t0) * 1000.0
    print(
        f"[sprite-sidecar] generated {n} sprites in {elapsed_ms:.0f}ms ({_device}, load {load_seconds:.2f}s)",
        file=sys.stderr,
        flush=True,
    )
    return {
        "candidates": candidates,
        "device": _device,
        "timing_ms": round(elapsed_ms, 1),
        "stats": gen.stats,
    }


def handle(method: str, params: dict, emit):
    if method == "sprite.generate":
        return handle_sprite_generate(params, emit)
    if method == "pack.generate":
        return handle_pack_generate(params, emit)
    if method == "ping":
        return {"ok": True, "device": _device, "loaded": _pipeline is not None}
    raise ValueError(f"unknown method: {method}")


if __name__ == "__main__":
    serve(handle)
