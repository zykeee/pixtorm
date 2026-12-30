"""Deterministic pixel operations and local Solstice edit helpers shared by motion recipes.

Pure NumPy transforms (rotate, shift, lean, tilt, flash, palette snap, glow) are deterministic and
model-free. Model-backed helpers wrap the vendored Pixel Art Nodes core (Item Mask, Inpaint, Item
Extract, Paper Doll, Expression Sheet, Turnaround, Walk/Idle repair) and never call the network.
"""
from __future__ import annotations

import math
import os
import re

import numpy as np
import torch
from PIL import Image

from pixelart import equip, expressions as expr, idle, palette as pal, sampling, turnaround as ta

SIZE = 32
WEAPON_RE = re.compile(
    r"\b(sword|swords|axe|axes|blade|blades|dagger|daggers|knife|knives|spear|spears|lance|lances|"
    r"halberd|halberds|staff|staves|wand|wands|bow|bows|crossbow|crossbows|arrow|arrows|hammer|hammers|"
    r"mace|maces|club|clubs|scythe|scythes|katana|katanas|rapier|rapiers|shield|shields|gun|guns|"
    r"pistol|pistols|rifle|rifles|musket|muskets|orb|orbs|torch|torches)\b",
    re.IGNORECASE,
)


def _opaque(rgba):
    return rgba[..., 3] > 127


def shift_rgba(rgba, dy=0, dx=0):
    return idle.shift_all(rgba, dy, dx)


def lean_upper(rgba, split, dx):
    """Shift rows above `split` horizontally by `dx`; lower rows stay put."""
    if dx == 0:
        return rgba.copy()
    out = rgba.copy()
    shifted = idle.shift_all(rgba, 0, dx)
    out[:split] = shifted[:split]
    return out


def tilt_upper(rgba, split, max_dx):
    """Progressive pixel shear above `split`: the top row moves `max_dx` px, the waist row 0 px."""
    if max_dx == 0 or split <= 1:
        return rgba.copy()
    out = rgba.copy()
    for y in range(split):
        t = (split - 1 - y) / max(1, split - 1)
        dx = int(round(max_dx * t))
        if dx:
            row = idle.shift_all(rgba[y : y + 1], 0, dx)
            out[y : y + 1] = row
    return out


def rotate_rgba(rgba, angle_deg, pivot):
    """Nearest-neighbor rigid rotation around `pivot` (x, y); binary alpha, transparent outside the canvas."""
    if abs(angle_deg) < 1e-6:
        return rgba.copy()
    h, w = rgba.shape[:2]
    rad = math.radians(angle_deg)
    c, s = math.cos(rad), math.sin(rad)
    px, py = float(pivot[0]), float(pivot[1])
    yy, xx = np.mgrid[0:h, 0:w]
    dx = xx - px
    dy = yy - py
    sx = np.rint(px + c * dx + s * dy).astype(int)
    sy = np.rint(py - s * dx + c * dy).astype(int)
    valid = (sx >= 0) & (sx < w) & (sy >= 0) & (sy < h)
    out = np.zeros_like(rgba)
    src = rgba[sy.clip(0, h - 1), sx.clip(0, w - 1)]
    keep = valid & _opaque(src)
    out[keep] = src[keep]
    out[keep, 3] = 255
    return out


def cut_mask(rgba, mask):
    out = np.zeros_like(rgba)
    sel = mask & _opaque(rgba)
    out[sel] = rgba[sel]
    return out


def erase_mask(rgba, mask):
    out = rgba.copy()
    out[mask] = 0
    return out


def composite_over(base, layer):
    out = base.copy()
    sel = _opaque(layer)
    out[sel] = layer[sel]
    return out


def snap_frames(frames, base):
    if not frames:
        return frames
    return list(idle.snap_to_sprite(np.stack(frames), base))


def flash_frame(frame, base, amount):
    """Blend opaque pixels toward white, then snap back to the base sprite's own palette."""
    if amount <= 0:
        return frame.copy()
    out = frame.copy()
    sel = _opaque(out)
    rgb = out[..., :3].astype(np.float32)
    rgb[sel] = np.clip(rgb[sel] * (1.0 - amount) + 255.0 * amount, 0, 255)
    out[..., :3] = np.rint(rgb).astype(np.uint8)
    return idle.snap_to_sprite(out[None], base)[0]


def palette_colors(base):
    """Unique opaque colours of the base sprite, brightest first."""
    px = base[..., :3][_opaque(base)].astype(np.float32)
    if len(px) == 0:
        return []
    uniq = np.unique(px.astype(np.uint8), axis=0)
    lum = uniq.astype(np.float32) @ np.array([0.299, 0.587, 0.114], np.float32)
    return [tuple(int(v) for v in c) for c in uniq[np.argsort(-lum)]]


def add_glow(frame, cx, cy, radius, colors, only_empty=True):
    """Palette-locked spark around (cx, cy): brightest base colour at the core, next bright outside."""
    if radius <= 0 or not colors:
        return frame
    out = frame.copy()
    h, w = out.shape[:2]
    for dy in range(-radius, radius + 1):
        for dx in range(-radius, radius + 1):
            dist = abs(dx) + abs(dy)
            if dist > radius:
                continue
            x, y = int(cx) + dx, int(cy) + dy
            if not (0 <= x < w and 0 <= y < h):
                continue
            if only_empty and _opaque(out)[y, x]:
                continue
            col = colors[0] if dist <= max(1, radius - 1) else colors[min(1, len(colors) - 1)]
            out[y, x, :3] = col
            out[y, x, 3] = 255
    return out


def arm_region_mask(base, facing="right"):
    """Fallback forward-side arm/weapon region when text masking finds no item."""
    y0, x0, y1, x1 = idle.bbox(base)
    h = y1 - y0 + 1
    w = x1 - x0 + 1
    mask = np.zeros(base.shape[:2], bool)
    r0 = max(y0, int(round(y0 + 0.28 * h)))
    r1 = min(y1 + 1, int(round(y0 + 0.86 * h)))
    if facing == "left":
        c0, c1 = x0, min(x1 + 1, int(round(x0 + 0.45 * w)))
    else:
        c0, c1 = max(x0, int(round(x0 + 0.55 * w))), x1 + 1
    mask[r0:r1, c0:c1] = True
    return mask & _opaque(base)


def find_weapon(prompt):
    m = WEAPON_RE.search(prompt or "")
    return m.group(1).lower() if m else None


_NON_MELEE = {
    "shield", "shields", "bow", "bows", "crossbow", "crossbows", "arrow", "arrows", "orb", "orbs",
    "torch", "torches", "gun", "guns", "pistol", "pistols", "rifle", "rifles", "musket", "muskets",
}
_PLURALS = {
    "swords": "sword", "axes": "axe", "blades": "blade", "daggers": "dagger", "knives": "knife",
    "spears": "spear", "lances": "lance", "halberds": "halberd", "staves": "staff", "wands": "wand",
    "hammers": "hammer", "maces": "mace", "clubs": "club", "scythes": "scythe", "katanas": "katana",
    "rapiers": "rapier",
}


def melee_weapon(prompt):
    """The prompt's weapon word for melee pose prompts, or 'sword' when there is none/non-melee."""
    word = find_weapon(prompt)
    if not word or word in _NON_MELEE:
        return "sword"
    return _PLURALS.get(word, word)


def pose_prompt(prompt, pose_words):
    """Insert pose words before an existing view phrase (else append them)."""
    prompt = (prompt or "").strip()
    m = re.search(
        r",\s*((?:front|side|back|three-quarter|three quarter)\s+view)\b", prompt, re.IGNORECASE
    )
    if m:
        return f"{prompt[:m.start()]}, {pose_words}{prompt[m.start():]}"
    base = prompt.rstrip(", ")
    return f"{base}, {pose_words}" if base else pose_words


def _bbox(rgba):
    ys, xs = np.nonzero(_opaque(rgba))
    if len(ys) == 0:
        return None
    return int(ys.min()), int(xs.min()), int(ys.max()), int(xs.max())


def align_to_base(base, frame, ground=True):
    """Translate `frame` so its centre matches the base's silhouette centre and its feet sit on the baseline."""
    bb, fb = _bbox(base), _bbox(frame)
    if fb is None:
        return frame.copy()
    if bb is None:
        return frame.copy()
    dx = int(round(((bb[1] + bb[3]) / 2.0) - ((fb[1] + fb[3]) / 2.0)))
    dy = (bb[2] - fb[2]) if ground else 0
    if dx == 0 and dy == 0:
        return frame.copy()
    return shift_rgba(frame, dy, dx)


@torch.inference_mode()
def pose_keyframes(ctx, base, prompt, poses, seed, window_end=0.6, palette_lock=True, progress=None,
                   blocks="enc,dec"):
    """Draw one pose per prompt with reference attention to `base` and align each frame to the base.

    The same seed's noise path is used for every pose; reference attention is enabled for
    t <= window_end so the pose layout forms from the pose words while colours, outfit and details
    come from the source sprite. Returns aligned uint8 RGBA frames.
    """
    poses = [str(p).strip() for p in poses if str(p).strip()]
    if not poses:
        return []
    seed = int(seed)
    base_x = idle.to_model(base, ctx.device)
    base_cond = ctx.encode(prompt)[0]
    encoded = [ctx.encode(pose_prompt(prompt, pose)) for pose in poses]
    cond = tuple(torch.cat([e[0][i] for e in encoded]) for i in range(3))
    uncond = tuple(torch.cat([e[1][i] for e in encoded]) for i in range(3))
    sampler = (
        ctx.sampler if str(ctx.sampler).startswith("pixel_art_") else sampling.native(ctx.sampler)
    )
    steps = int(ctx.steps)
    callback = None
    if progress is not None:
        callback = lambda i, _x: progress(min(1.0, (i + 1) / max(1, steps)))
    call = None
    if float(window_end) > 0:
        call = ta.reference_call(
            ctx.backend, base_x, base_cond, ta.noise(seed + ta.REF_SEED_OFFSET, ctx.device),
            (0.0, float(window_end)), blocks,
        )
    x = sampling.sample(
        ctx.backend, cond, uncond, steps, ctx.guidance, seed, sampler, callback=callback,
        interrupt=ctx.interrupt, shape=(len(poses), 4, 32, 32), call=call,
        scheduler="pixel_art_uniform",
    )
    frames = list(idle.to_rgba(x))
    if palette_lock:
        frames = list(idle.snap_to_sprite(np.stack(frames), base))
    return [align_to_base(base, frame) for frame in frames]


def weapon_query_caption(prompt, style="golden"):
    """Query caption that changes only the weapon's colour so DiffEdit highlights the item."""
    if not prompt:
        return None
    m = WEAPON_RE.search(prompt)
    if not m:
        return None
    word = m.group(1)
    phrase = {"golden": "a golden", "glowing": "a glowing golden"}.get(style, "a golden")
    pat = re.compile(
        r"(?i)\b(holding|wielding|carrying|with)\s+(?:a\s+|an\s+|the\s+)?(?:[\w-]+\s+){0,2}" + re.escape(word) + r"\b"
    )
    if pat.search(prompt):
        return pat.sub(lambda mm: f"{mm.group(1)} {phrase} {word}", prompt, count=1)
    pat2 = re.compile(r"(?i)(?:\b(?:a|an|the)\s+)?(?:[\w-]+\s+){0,2}" + re.escape(word) + r"\b")
    if pat2.search(prompt):
        return pat2.sub(f"{phrase} {word}", prompt, count=1)
    return f"{prompt}, {phrase} {word}"


def strip_weapon_caption(prompt):
    """Prompt without the weapon clause, used to repaint body pixels hidden by the weapon/arm."""
    if not prompt:
        return prompt
    m = WEAPON_RE.search(prompt)
    if not m:
        return prompt
    word = m.group(1)
    pat = re.compile(
        r"(?i),?\s*\b(?:holding|wielding|carrying|with)\s+(?:a\s+|an\s+|the\s+)?(?:[\w-]+\s+){0,4}"
        + re.escape(word)
        + r"\b"
    )
    cleaned = pat.sub("", prompt)
    if cleaned == prompt:
        cleaned = WEAPON_RE.sub("", prompt)
    cleaned = re.sub(r"\s*,\s*,+", ", ", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip(" ,")
    return cleaned or prompt


def _sprite_mask_from_file(path):
    img = Image.open(path).convert("RGBA")
    if img.size != (SIZE, SIZE):
        img = img.resize((SIZE, SIZE), Image.Resampling.NEAREST)
    arr = np.asarray(img)
    if arr[..., 3].min() < 128:
        return arr[..., 3] > 127
    return (arr[..., :3].mean(-1) > 127) & (arr[..., 3] > 127)


def item_mask(ctx, base, prompt, query, seed, threshold=0.45, grow=1, reach=1, room=0, draws=8, guidance=None):
    """Item Mask (DiffEdit): returns (bool [32, 32], relevance tensor)."""
    x = idle.to_model(base, ctx.device)
    cond, uncond = ctx.encode(prompt)
    qcond, _ = ctx.encode(query)
    guidance = ctx.guidance if guidance is None else guidance
    rel = equip.diffedit(ctx.backend, x, cond, qcond, uncond, guidance, seed, draws=draws,
                         interrupt=ctx.interrupt)
    sil = (x[:, 3:] > 0).float()
    mask = equip.map_to_mask(rel, threshold, grow, sil, reach, room)
    return mask[0, 0].bool().cpu().numpy(), rel


def prepare_action_mask(ctx, base, prompt, params, seed, facing, recipe_id, style="golden"):
    """Provided mask_path, else DiffEdit item mask, else deterministic forward arm region."""
    mask_path = str(params.get("mask_path") or "").strip()
    query = str(params.get("query_caption") or "").strip()
    if mask_path:
        if not os.path.isfile(mask_path):
            raise ValueError(f"mask_path not found: {mask_path}")
        mask = _sprite_mask_from_file(mask_path) & _opaque(base)
        source = "provided"
    else:
        if not query:
            query = weapon_query_caption(prompt, style=style)
        mask = None
        source = "diffedit"
        if query and prompt and query.strip().lower() != prompt.strip().lower():
            mask, _rel = item_mask(ctx, base, prompt, query, seed)
        opaque = int(_opaque(base).sum())
        if mask is None or int(mask.sum()) < 3 or int(mask.sum()) > max(8, int(0.5 * opaque)):
            mask = arm_region_mask(base, facing)
            source = "fallback"
    if int(mask.sum()) == 0:
        mask = arm_region_mask(base, facing)
        source = "fallback"
    return mask, {"mask_source": source, "query_caption": query or "", "recipe_id": recipe_id,
                  "mask_pixels": int(mask.sum())}


def mask_pivot(base, mask, facing="right"):
    ys, xs = np.nonzero(mask)
    if len(xs) == 0:
        y0, x0, y1, x1 = idle.bbox(base)
        cx = x0 if facing == "left" else x1
        return (float(cx), float(round((y0 + y1) / 2)))
    y0, y1, x0, x1 = int(ys.min()), int(ys.max()), int(xs.min()), int(xs.max())
    px = x1 if facing == "left" else x0
    py = int(round(y0 + 0.7 * (y1 - y0)))
    return (float(px), float(py))


def inpaint_masked(ctx, base, mask, prompt, seed, strength=1.0, resample=2, progress=None):
    """Pixel Art Inpaint confined to `mask`; every other pixel stays exactly as in `base`."""
    known = idle.to_model(base, ctx.device)
    keep = torch.from_numpy((~mask).astype(np.float32))[None, None].to(ctx.device)
    cond, uncond = ctx.encode(prompt)
    total = max(1, ctx.steps)
    cb = (lambda i, _x: progress(min(i, total), total)) if progress is not None else None
    x = equip.inpaint(ctx.backend, known, keep, cond, uncond, ctx.steps, ctx.guidance, seed, ctx.sampler,
                      resample=resample, strength=strength, callback=cb, interrupt=ctx.interrupt)
    return idle.to_rgba(x)[0]


@torch.inference_mode()
def item_extract(ctx, base, mask, prompt, seed, pad=3, centre=True, palette_lock=True, resample=2):
    """Pixel Art Item Extract: returns (centred item, layer at its original place)."""
    x = idle.to_model(base, ctx.device)
    m = torch.from_numpy(mask.astype(np.float32))[None, None].to(ctx.device)
    layer, keep, (dy, dx) = equip.extract_setup(x, m, pad, centre)
    palette = None
    if palette_lock:
        colours = equip.palette_of(x, m)
        if len(colours):
            palette = pal.Palette(tuple(tuple(int(round(v * 255)) for v in c) for c in colours.tolist()))
    cond, uncond = ctx.encode(prompt)
    out = equip.inpaint(ctx.backend, layer, keep, cond, uncond, ctx.steps, ctx.guidance, seed, ctx.sampler,
                        resample=resample, strength=1.0, x0_hook=pal.guide(palette),
                        finish=lambda y: pal.snap(y, palette), interrupt=ctx.interrupt)
    item = idle.to_rgba(out)[0]
    original = idle.to_rgba(equip.shift(out, -dy, -dx, equip.TRANSPARENT))[0]
    return item, original


def paper_doll(base, layer, behind=False, dy=0, dx=0):
    """Pixel Art Paper Doll: layer `layer` over (or behind) `base`; no model."""
    b = idle.to_model(base)
    l = idle.to_model(layer)
    if dy or dx:
        l = equip.shift(l, dy, dx, equip.TRANSPARENT)
    return idle.to_rgba(equip.composite(b, l, behind))[0]


class _Ref:
    def __init__(self, backend, call):
        self.call, self.device = call, backend.device
        self.guided, self.self_cond, self.model = backend.guided, backend.self_cond, backend.model


def reference_backend(ctx, base, prompt, seed, window_end):
    if window_end <= 0:
        return ctx.backend
    call = ta.reference_call(ctx.backend, idle.to_model(base, ctx.device), ctx.encode(prompt)[0],
                             ta.noise(seed + ta.REF_SEED_OFFSET, ctx.device), (0.0, window_end))
    return _Ref(ctx.backend, call)


def repair_frames(ctx, base, frames, prompt, seed, t, keep=None, window_end=0.6):
    """Light Solstice img2img cleanup of `frames` with reference attention to `base`."""
    if t <= 0:
        return frames
    backend = reference_backend(ctx, base, prompt, seed, window_end)
    x = idle.to_model(np.stack(frames), ctx.device)
    noise = ta.noise(seed, ctx.device).expand(len(frames), -1, -1, -1)
    keep_t = None
    if keep is not None:
        keep_t = torch.from_numpy(np.stack(keep).astype(np.float32))[:, None].to(ctx.device)
    cond, uncond = ctx.encode(prompt)
    out = idle.masked_sample(backend, cond, uncond, noise, x, t, keep_t, ctx.steps, ctx.guidance,
                             ctx.sampler, ctx.interrupt)
    return list(idle.to_rgba(out))


@torch.inference_mode()
def expression_sheet(ctx, base, prompt, names, seed, method="reference", head=0.0, threshold=None,
                     snap=True, rerolls=None, progress=None):
    """Expression Sheet via the vendored expressions.py."""
    from pixelart import expressions as ex

    method = method or "reference"
    if method not in ex.METHODS:
        raise ValueError(f"expression method must be one of {', '.join(ex.METHODS)}")
    threshold = ex.FACE_THRESHOLD if threshold is None else float(threshold)
    callback = (lambda i, total: progress(i, total)) if progress is not None else None
    return ex.draw(ctx.backend, ctx.encode, prompt, list(names), seed, ctx.steps, ctx.guidance,
                   sampling.native(ctx.sampler), method=method, base=base, face=None,
                   threshold=threshold, head=float(head), snap=bool(snap), rerolls=rerolls or {},
                   scheduler="pixel_art_uniform", interrupt=ctx.interrupt, callback=callback)


@torch.inference_mode()
def turnaround_views(ctx, base, prompt, views, seed, window_end=0.6, mirror=True, reroll="",
                     progress=None):
    """Turnaround via the vendored turnaround.py, using `base` as the front anchor sprite."""
    picked = ta.parse_views(",".join(views) if isinstance(views, (list, tuple)) else views)
    rerolls = ta.parse_rerolls(reroll or "")
    front = idle.to_model(base, ctx.device)
    callback = (lambda i, total: progress(i, total)) if progress is not None else None
    drawn = ta.draw(ctx.backend, ctx.encode, prompt, picked, seed, ctx.steps, ctx.guidance,
                    sampling.native(ctx.sampler), window_end=float(window_end), mirror=bool(mirror),
                    front=front, rerolls=rerolls, scheduler="pixel_art_uniform",
                    interrupt=ctx.interrupt, callback=callback)
    frames = {v: idle.to_rgba(drawn[v])[0] for v in picked}
    return frames, picked
