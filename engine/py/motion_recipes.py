"""Data-driven motion recipe registry and local-only handlers for Solstice motion output.

Every motion is an entry in RECIPES. Each recipe describes accepted views/categories, frame
counts, frame duration, loop flag, palette policy, the deterministic transforms it applies and
which local Solstice repaint/edit step it uses. The sidecar dispatches `solstice.animate` through
`run_motion`, so walk/hop/idle/static keep their legacy output files and metadata while new
actions share the same artifact layout (frame_XX.png, strip.png, preview.gif + metadata).

All transforms are deterministic and local; no network, cloud API or new model weights are used.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Callable

import numpy as np

from pixelart import expressions as ex
from pixelart import idle as sol_idle
from pixelart import walk as sol_walk

import recipe_ops as ops
import inbetween as ib

Progress = Callable[[float, str], None]


def _finalize_pose_frames(base, frames, palette_lock: bool = True):
    """Safety net for generated pose frames: align to the base baseline/centre, then palette lock."""
    out = [ops.align_to_base(base, frame) for frame in frames]
    if palette_lock:
        out = ops.snap_frames(out, base)
    return out


@dataclass(frozen=True)
class MotionRecipe:
    id: str
    strategy: str
    views: tuple[str, ...] = ("front", "side", "back")
    categories: tuple[str, ...] = ("*",)
    frame_options: tuple[int, ...] = ()
    default_frames: int = 4
    frame_ms: int = 120
    loop: bool = True
    palette_lock: bool = True
    needs_model: bool = True
    experimental: bool = False
    enabled: bool = True
    transforms: tuple[str, ...] = ()
    repaint: str = "none"
    description: str = ""


@dataclass
class RecipeResult:
    frames: list
    info: str
    mode: str
    frame_ms: int | None = None
    loop: bool | None = None
    experimental: bool | None = None
    meta: dict = field(default_factory=dict)


RECIPES: dict[str, MotionRecipe] = {
    "static": MotionRecipe(
        id="static", strategy="static", frame_options=(1,), default_frames=1, frame_ms=120,
        loop=False, palette_lock=True, needs_model=False,
        transforms=("identity",), repaint="none",
        description="A single static frame (source sprite).",
    ),
    "walk": MotionRecipe(
        id="walk", strategy="walk", frame_options=(4, 6, 8), default_frames=6, frame_ms=120,
        loop=True, transforms=("leg_shear", "body_bob"), repaint="legs_reference",
        description="Walk cycle: procedural leg stride + 1 px body bob, light Solstice leg repair.",
    ),
    "hop": MotionRecipe(
        id="hop", strategy="hop", frame_options=(4, 6, 8), default_frames=4, frame_ms=120,
        loop=True, transforms=("squash_stretch", "vertical_hop"), repaint="whole_reference",
        description="Hop cycle for slimes/blobs: squash, stretch and vertical hop.",
    ),
    "idle": MotionRecipe(
        id="idle", strategy="idle", frame_options=(2, 3, 4), default_frames=4, frame_ms=120,
        loop=True, transforms=("idle_mode",), repaint="idle_mode_specific",
        description="Idle loop (body/float/flame/liquid/sway) with palette lock.",
    ),
    "run": MotionRecipe(
        id="run", strategy="run", views=("front", "side", "back"), categories=("character",),
        frame_options=(4, 6, 8), default_frames=6, frame_ms=80, loop=True,
        transforms=("pose_keyframes", "alternate_stride"),
        repaint="reference_pose",
        description="Run cycle: reference-guided left/right stride poses alternating at a fast cadence.",
    ),
    "jump": MotionRecipe(
        id="jump", strategy="jump", views=("front", "side"), categories=("character",),
        frame_options=(6,), default_frames=6, frame_ms=90, loop=False,
        transforms=("pose_keyframes_crouch", "pose_keyframes_air", "ground_align", "vertical_arc"),
        repaint="reference_pose",
        description="Jump one-shot: reference-guided crouch and tucked airborne poses with a vertical arc.",
    ),
    "hurt": MotionRecipe(
        id="hurt", strategy="hurt", views=("front", "side", "back"), categories=("character",),
        frame_options=(4,), default_frames=4, frame_ms=90, loop=False,
        transforms=("recoil_shift", "upper_body_tilt", "palette_flash"), repaint="optional_expression",
        description="Hurt reaction: recoil shift/tilt with a palette-locked flash; optional expression.",
    ),
    "emote": MotionRecipe(
        id="emote", strategy="emote", views=("front", "side"), categories=("character",),
        frame_options=(4,), default_frames=4, frame_ms=140, loop=True,
        transforms=("pose_keyframes", "emote_pose", "small_bob"),
        repaint="reference_pose",
        description="Emote loop: reference-guided emotional pose (cheer, slump, fists, hands up) with a small bob.",
    ),
    "slash": MotionRecipe(
        id="slash", strategy="slash", views=("side",), categories=("character",),
        frame_options=(4,), default_frames=4, frame_ms=90, loop=False,
        transforms=("pose_keyframes_windup", "pose_keyframes_strike", "pose_keyframes_follow"),
        repaint="reference_pose",
        description="Side slash: reference-guided windup, downward strike and follow-through poses.",
    ),
    "cast": MotionRecipe(
        id="cast", strategy="cast", views=("front", "side"), categories=("character",),
        frame_options=(4,), default_frames=4, frame_ms=110, loop=False,
        transforms=("pose_keyframes_raise", "pose_keyframes_cast"),
        repaint="reference_pose",
        description="Cast: reference-guided raised-hand and spell-release poses returning to the base sprite.",
    ),
    "shoot": MotionRecipe(
        id="shoot", strategy="shoot", views=("side",), categories=("character",),
        frame_options=(4,), default_frames=4, frame_ms=90, loop=False,
        transforms=("pose_keyframes_aim", "pose_keyframes_release"),
        repaint="reference_pose",
        description="Shoot: reference-guided aim and arrow-release poses returning to the base sprite.",
    ),
    "block": MotionRecipe(
        id="block", strategy="block", views=("front", "side"), categories=("character",),
        frame_options=(4,), default_frames=4, frame_ms=140, loop=True,
        transforms=("pose_keyframes_guard", "body_bob"),
        repaint="reference_pose",
        description="Guard loop: reference-guided shield-up pose with a subtle breathing bob.",
    ),
    "custom": MotionRecipe(
        id="custom", strategy="custom", views=("front", "side", "back"), categories=("character",),
        frame_options=(), default_frames=4, frame_ms=120, loop=False,
        transforms=("pose_keyframes", "plan_sequence"),
        repaint="reference_pose",
        description="Planned motion: reference-guided poses assembled from a local planner's pose plan.",
    ),
}

HANDLERS: dict[str, Callable] = {}
EXPRESSIONS_SUBSET = ("happy", "sad", "angry", "surprised")


def handler(strategy: str):
    def deco(fn):
        HANDLERS[strategy] = fn
        return fn

    return deco


def get_recipe(motion: str) -> MotionRecipe:
    recipe = RECIPES.get(motion)
    if recipe is None:
        raise ValueError(f"unsupported motion: {motion}")
    if not recipe.enabled:
        raise ValueError(f"motion '{motion}' is disabled")
    return recipe


def _bool(params: dict, key: str, default: bool) -> bool:
    value = params.get(key)
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return bool(value)
    return str(value).strip().lower() not in ("0", "false", "no", "off", "")


def _int(params: dict, key: str, default: int) -> int:
    value = params.get(key)
    if value is None or value == "":
        return default
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _float(params: dict, key: str, default: float) -> float:
    value = params.get(key)
    if value is None or value == "":
        return default
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _facing(params: dict) -> str:
    return "left" if str(params.get("facing") or "right").strip().lower() == "left" else "right"


def _dir(facing: str) -> int:
    return 1 if facing == "left" else -1


def _other_dir(facing: str) -> int:
    """+1 when the sprite faces right, -1 when it faces left."""
    return -1 if facing == "left" else 1


def coerce_frames(recipe: MotionRecipe, raw) -> int:
    if recipe.id == "static":
        return 1
    try:
        n = int(raw) if raw is not None and raw != "" else recipe.default_frames
    except (TypeError, ValueError):
        n = recipe.default_frames
    if recipe.id in ("walk", "hop"):
        if n not in (4, 6, 8):
            n = min((4, 6, 8), key=lambda x: abs(x - n))
        return n
    if recipe.id == "idle":
        return n if n in (2, 3, 4) else 4
    if recipe.frame_options:
        if n in recipe.frame_options:
            return n
        return recipe.default_frames
    return n


def validate_request(recipe: MotionRecipe, params: dict) -> tuple[str, int]:
    category = str(params.get("category") or "character").strip().lower() or "character"
    if "*" not in recipe.categories and category not in recipe.categories:
        raise ValueError(
            f"motion '{recipe.id}' is not available for category '{category}' "
            f"(supported: {', '.join(recipe.categories)})"
        )
    raw_view = str(params.get("view") or "").strip().lower()
    if raw_view in ("front", "side", "back"):
        view = raw_view
    elif recipe.categories == ("*",):
        view = "auto"
    elif len(recipe.views) == 1:
        view = recipe.views[0]
    else:
        view = recipe.views[0]
    if view != "auto" and view not in recipe.views:
        if recipe.views == ("side",):
            raise ValueError(f"motion '{recipe.id}' requires a side view (got '{view}')")
        raise ValueError(
            f"motion '{recipe.id}' supports views: {', '.join(recipe.views)} (got '{view}')"
        )
    return view, coerce_frames(recipe, params.get("frames"))


def _make_progress(recipe: MotionRecipe, progress: Progress | None) -> Progress:
    if progress is None:
        return lambda pct, msg="": None
    return progress


@handler("static")
def _static(ctx, base, prompt, recipe, params, progress):
    return RecipeResult(frames=[base.copy()], info="static", mode="static", loop=False)


@handler("walk")
def _walk(ctx, base, prompt, recipe, params, progress):
    progress = _make_progress(recipe, progress)
    view = params["_view"]
    frames = params["_frames"]
    seed = _int(params, "seed", 0)
    kind = str(params.get("kind") or "auto")
    if kind not in sol_walk.KINDS:
        kind = "auto"
    method = str(params.get("method") or "shear")
    if method not in sol_walk.METHODS:
        method = "shear"
    repair = _float(params, "repair", 0.35)
    window_end = _float(params, "window_end", 0.6)
    facing = _facing(params)
    palette_lock = _bool(params, "palette_lock", True)

    def on_progress(done: int, total: int) -> None:
        progress(100.0 * done / max(1, total), f"Leg redraw {done}/{total}")

    frames_out, info = sol_walk.walk(
        ctx, base, prompt, view=view, kind=kind, frames=frames, seed=seed, method=method,
        repair=repair, window_end=window_end, facing=facing, palette_lock=palette_lock,
        progress=on_progress if method == "redraw" else None,
    )
    progress(100.0, "")
    return RecipeResult(frames=frames_out, info=info, mode=info)


@handler("hop")
def _hop(ctx, base, prompt, recipe, params, progress):
    progress = _make_progress(recipe, progress)
    frames = params["_frames"]
    seed = _int(params, "seed", 0)
    repair = _float(params, "repair", 0.35)
    window_end = _float(params, "window_end", 0.6)
    palette_lock = _bool(params, "palette_lock", True)
    frames_out, info = sol_walk.walk(
        ctx, base, prompt, view=params["_view"], kind="hop", frames=frames, seed=seed,
        method="shear", repair=repair, window_end=window_end, palette_lock=palette_lock,
    )
    progress(100.0, "")
    return RecipeResult(frames=frames_out, info=info, mode=info)


@handler("idle")
def _idle(ctx, base, prompt, recipe, params, progress):
    progress = _make_progress(recipe, progress)
    frames = params["_frames"]
    seed = _int(params, "seed", 0)
    mode = str(params.get("idle_mode") or "auto")
    if mode not in sol_idle.MODES:
        mode = "auto"
    palette_lock = _bool(params, "palette_lock", True)
    g, check = sol_idle.blink_settings(ctx.backend, ctx.guidance, 0.0, "auto")
    frames_out, used = sol_idle.animate(
        ctx, base, prompt, mode=mode, seed=seed, frames=frames, repair=0.2,
        palette_lock=palette_lock, blink_guidance=g, blink_check=check,
    )
    progress(100.0, "")
    return RecipeResult(frames=frames_out, info=used, mode=used)


RUN_POSES = ("running, left leg forward", "running, right leg forward")


@handler("run")
def _run(ctx, base, prompt, recipe, params, progress):
    progress = _make_progress(recipe, progress)
    view = params["_view"]
    frames = params["_frames"]
    seed = _int(params, "seed", 0)
    palette_lock = _bool(params, "palette_lock", True)
    window_end = _float(params, "window_end", 0.6)
    progress(8.0, "Drawing run poses")
    poses = ops.pose_keyframes(
        ctx, base, prompt, RUN_POSES, seed, window_end=window_end, palette_lock=palette_lock,
        progress=lambda t: progress(8.0 + 80.0 * t, "Drawing run poses"),
    )
    if len(poses) < 2:
        raise ValueError("run keyframes did not generate")
    poses = _finalize_pose_frames(base, poses, palette_lock)
    out = [poses[i % 2].copy() for i in range(frames)]
    progress(100.0, "")
    return RecipeResult(frames=out, info=f"{view}, run, pose keyframes", mode=f"{view}, run")


JUMP_POSES = ("crouching down, preparing to jump", "jumping high in the air with legs tucked")


@handler("jump")
def _jump(ctx, base, prompt, recipe, params, progress):
    progress = _make_progress(recipe, progress)
    view = params["_view"]
    seed = _int(params, "seed", 0)
    palette_lock = _bool(params, "palette_lock", True)
    window_end = _float(params, "window_end", 0.6)
    progress(8.0, "Drawing crouch and air poses")
    poses = ops.pose_keyframes(
        ctx, base, prompt, JUMP_POSES, seed, window_end=window_end, palette_lock=palette_lock,
        progress=lambda t: progress(8.0 + 80.0 * t, "Drawing jump poses"),
    )
    if len(poses) < 2:
        raise ValueError("jump keyframes did not generate")
    poses = _finalize_pose_frames(base, poses, palette_lock)
    crouch, air = poses[0], poses[1]
    lift = max(0, min(3, int(sol_idle.bbox(air)[0])))
    up = ops.shift_rgba(air, -lift, 0) if lift else air.copy()
    fall = ops.shift_rgba(air, -(lift - 1), 0) if lift > 1 else up.copy()
    frames = [base.copy(), crouch.copy(), up, fall, crouch.copy(), base.copy()]
    progress(100.0, "")
    return RecipeResult(frames=frames, info=f"{view}, jump, pose keyframes", mode=f"{view}, jump")


@handler("hurt")
def _hurt(ctx, base, prompt, recipe, params, progress):
    progress = _make_progress(recipe, progress)
    view = params["_view"]
    seed = _int(params, "seed", 0)
    facing = _facing(params)
    palette_lock = _bool(params, "palette_lock", True)
    expr_name = str(params.get("expression") or "").strip().lower()
    work_base = base
    detail = "recoil"
    if expr_name and expr_name not in ("none", "auto", "off"):
        if expr_name not in ex.EXPRESSIONS or expr_name == "neutral":
            raise ValueError(
                f"hurt expression must be one of {', '.join(e for e in ex.EXPRESSIONS if e != 'neutral')}"
            )
        if not prompt:
            raise ValueError("prompt is required for hurt expression")
        progress(10.0, f"Expression {expr_name}")
        out = ops.expression_sheet(
            ctx, base, prompt, [expr_name], seed, method="reference", snap=palette_lock,
            progress=lambda i, total: progress(10.0 + 55.0 * i / max(1, total), f"Expression {expr_name}"),
        )
        work_base = out["frames"][0]
        detail = f"recoil+{expr_name}"

    split = sol_idle.split_row(work_base, 0.55)
    d = _other_dir(facing)
    progress(75.0, "Applying recoil")
    if view == "side":
        frames = [
            work_base.copy(),
            ops.flash_frame(ops.shift_rgba(ops.tilt_upper(work_base, split, -2 * d), 0, -2 * d), work_base, 0.5),
            ops.flash_frame(ops.shift_rgba(ops.tilt_upper(work_base, split, -d), 0, -d), work_base, 0.22),
            work_base.copy(),
        ]
    else:
        frames = [
            work_base.copy(),
            ops.flash_frame(ops.shift_rgba(ops.tilt_upper(work_base, split, d), -1, 0), work_base, 0.5),
            ops.flash_frame(ops.shift_rgba(work_base, -1, 0), work_base, 0.22),
            work_base.copy(),
        ]
    if palette_lock:
        frames = ops.snap_frames(frames, work_base)
    progress(100.0, "")
    return RecipeResult(frames=frames, info=f"{view}, hurt, {detail}", mode="hurt", meta={"expression": expr_name or ""})


EMOTE_POSES = {
    "happy": "cheering happily with both arms raised",
    "sad": "sad, head lowered, shoulders slumped",
    "angry": "angry, clenching fists at the sides",
    "surprised": "surprised, hands raised up",
    "scared": "scared, cowering with hands raised",
    "laughing": "laughing happily with arms raised",
    "sleepy": "sleepy, yawning with a hand over the mouth",
}


@handler("emote")
def _emote(ctx, base, prompt, recipe, params, progress):
    progress = _make_progress(recipe, progress)
    view = params["_view"]
    seed = _int(params, "seed", 0)
    palette_lock = _bool(params, "palette_lock", True)
    window_end = _float(params, "window_end", 0.6)
    expr_name = str(params.get("expression") or "happy").strip().lower()
    if expr_name in ("", "neutral", "auto", "off"):
        expr_name = "happy"
    if expr_name not in EMOTE_POSES:
        raise ValueError(f"emote expression must be one of {', '.join(EMOTE_POSES)}")
    if not prompt:
        raise ValueError("prompt is required for motion 'emote'")
    progress(8.0, f"Drawing {expr_name} emote pose")
    poses = ops.pose_keyframes(
        ctx, base, prompt, [EMOTE_POSES[expr_name]], seed, window_end=window_end,
        palette_lock=palette_lock,
        progress=lambda t: progress(8.0 + 80.0 * t, f"Drawing {expr_name} emote"),
    )
    pose = _finalize_pose_frames(base, poses[:1], palette_lock)[0]
    up = ops.shift_rgba(pose, -1, 0)
    frames = [base.copy(), up, pose.copy(), base.copy()]
    progress(100.0, "")
    return RecipeResult(frames=frames, info=f"{view}, emote, {expr_name}", mode=expr_name,
                        meta={"expression": expr_name})


SLASH_POSES = (
    "raising the {weapon} overhead, winding up to strike",
    "swinging the {weapon} downward",
    "{weapon} swung down, follow through",
)
CAST_POSES = (
    "raising a hand to cast a spell",
    "casting a spell, hand thrust forward with glowing magic",
)
SHOOT_POSES = ("aiming a bow", "shooting an arrow from the bow")
BLOCK_POSES = ("holding a shield up, blocking with a shield",)


@handler("slash")
def _slash(ctx, base, prompt, recipe, params, progress):
    progress = _make_progress(recipe, progress)
    view = params["_view"]
    seed = _int(params, "seed", 0)
    palette_lock = _bool(params, "palette_lock", True)
    window_end = _float(params, "window_end", 0.6)
    weapon = ops.melee_weapon(prompt)
    poses = [p.format(weapon=weapon) for p in SLASH_POSES]
    progress(8.0, "Drawing slash key poses")
    drawn = ops.pose_keyframes(
        ctx, base, prompt, poses, seed, window_end=window_end, palette_lock=palette_lock,
        progress=lambda t: progress(8.0 + 80.0 * t, "Drawing slash poses"),
    )
    if len(drawn) < 3:
        raise ValueError("slash keyframes did not generate")
    drawn = _finalize_pose_frames(base, drawn, palette_lock)
    frames = [base.copy(), drawn[0].copy(), drawn[1].copy(), drawn[2].copy()]
    progress(100.0, "")
    return RecipeResult(frames=frames, info=f"{view}, slash, {weapon}, pose keyframes", mode="slash",
                        meta={"weapon": weapon})


@handler("cast")
def _cast(ctx, base, prompt, recipe, params, progress):
    progress = _make_progress(recipe, progress)
    view = params["_view"]
    seed = _int(params, "seed", 0)
    palette_lock = _bool(params, "palette_lock", True)
    window_end = _float(params, "window_end", 0.6)
    progress(8.0, "Drawing cast poses")
    drawn = ops.pose_keyframes(
        ctx, base, prompt, CAST_POSES, seed, window_end=window_end, palette_lock=palette_lock,
        progress=lambda t: progress(8.0 + 80.0 * t, "Drawing cast poses"),
    )
    if len(drawn) < 2:
        raise ValueError("cast keyframes did not generate")
    drawn = _finalize_pose_frames(base, drawn, palette_lock)
    frames = [base.copy(), drawn[0].copy(), drawn[1].copy(), base.copy()]
    progress(100.0, "")
    return RecipeResult(frames=frames, info=f"{view}, cast, pose keyframes", mode="cast")


@handler("shoot")
def _shoot(ctx, base, prompt, recipe, params, progress):
    progress = _make_progress(recipe, progress)
    view = params["_view"]
    seed = _int(params, "seed", 0)
    palette_lock = _bool(params, "palette_lock", True)
    window_end = _float(params, "window_end", 0.6)
    progress(8.0, "Drawing aim and release poses")
    drawn = ops.pose_keyframes(
        ctx, base, prompt, SHOOT_POSES, seed, window_end=window_end, palette_lock=palette_lock,
        progress=lambda t: progress(8.0 + 80.0 * t, "Drawing shoot poses"),
    )
    if len(drawn) < 2:
        raise ValueError("shoot keyframes did not generate")
    drawn = _finalize_pose_frames(base, drawn, palette_lock)
    frames = [base.copy(), drawn[0].copy(), drawn[1].copy(), base.copy()]
    progress(100.0, "")
    return RecipeResult(frames=frames, info=f"{view}, shoot, pose keyframes", mode="shoot")


@handler("block")
def _block(ctx, base, prompt, recipe, params, progress):
    progress = _make_progress(recipe, progress)
    view = params["_view"]
    seed = _int(params, "seed", 0)
    palette_lock = _bool(params, "palette_lock", True)
    window_end = _float(params, "window_end", 0.6)
    progress(8.0, "Drawing guard pose")
    drawn = ops.pose_keyframes(
        ctx, base, prompt, BLOCK_POSES, seed, window_end=window_end, palette_lock=palette_lock,
        progress=lambda t: progress(8.0 + 80.0 * t, "Drawing guard pose"),
    )
    if not drawn:
        raise ValueError("guard keyframe did not generate")
    guard = _finalize_pose_frames(base, drawn[:1], palette_lock)[0]
    split = sol_idle.split_row(guard, 0.45)
    bob = sol_idle.shift_rows(guard, split, 1)
    frames = [guard.copy(), bob, guard.copy(), bob.copy()]
    progress(100.0, "")
    return RecipeResult(frames=frames, info=f"{view}, block, pose keyframes", mode="block")


_VIEW_WORDS_RE = re.compile(r"\b(?:front|side|back|three[- ]quarter)\s+view\b", re.IGNORECASE)


def _clean_plan_pose(text) -> str:
    value = _VIEW_WORDS_RE.sub(" ", str(text or ""))
    value = re.sub(r"\s+", " ", value).strip(" ,;:.-")
    return value[:160]


@handler("custom")
def _custom(ctx, base, prompt, recipe, params, progress):
    progress = _make_progress(recipe, progress)
    view = params["_view"]
    seed = _int(params, "seed", 0)
    palette_lock = _bool(params, "palette_lock", True)
    window_end = _float(params, "window_end", 0.6)
    plan = params.get("pose_plan")
    if not isinstance(plan, dict):
        raise ValueError("custom motion requires a pose_plan")
    raw_poses = plan.get("poses")
    if not isinstance(raw_poses, list):
        raise ValueError("pose_plan.poses must be a list")
    poses = []
    for item in raw_poses:
        pose = _clean_plan_pose(item)
        if pose:
            poses.append(pose)
        if len(poses) >= 4:
            break
    if not poses:
        raise ValueError("pose_plan.poses must contain at least one pose")
    tokens = plan.get("sequence")
    sequence = []
    if isinstance(tokens, list):
        for token in tokens:
            if isinstance(token, str) and token.strip().lower() in ("base", "start", "source", "original"):
                sequence.append("base")
            elif isinstance(token, bool):
                continue
            elif isinstance(token, int) and 1 <= token <= len(poses):
                sequence.append(token)
            elif isinstance(token, str) and token.strip().isdigit() and 1 <= int(token) <= len(poses):
                sequence.append(int(token))
    if len(sequence) < 2:
        sequence = ["base"] + list(range(1, len(poses) + 1)) + ["base"]
    sequence = sequence[:12]
    try:
        frame_ms = int(round(float(plan.get("frame_ms", plan.get("frameMs", recipe.frame_ms)))))
    except (TypeError, ValueError):
        frame_ms = recipe.frame_ms
    frame_ms = max(60, min(200, frame_ms))
    loop = bool(plan.get("loop", False))
    label = _clean_plan_pose(plan.get("label") or plan.get("id") or "Custom Motion")[:40] or "Custom Motion"
    progress(8.0, f"Drawing {label} poses")
    drawn = ops.pose_keyframes(
        ctx, base, prompt, poses, seed, window_end=window_end, palette_lock=palette_lock,
        progress=lambda t: progress(8.0 + 80.0 * t, f"Drawing {label} poses"),
    )
    if len(drawn) < len(poses):
        raise ValueError("custom keyframes did not generate")
    drawn = _finalize_pose_frames(base, drawn, palette_lock)
    frames = [base.copy() if token == "base" else drawn[token - 1].copy() for token in sequence]
    if palette_lock:
        frames = ops.snap_frames(frames, base)
    mode = params.get("inbetween")
    if mode is None:
        mode = plan.get("inbetween", "auto")
    expanded = ib.expand_keyframes(
        frames, base, mode=mode, palette_lock=palette_lock, max_frames=12, loop=loop,
        model_path=params.get("inbetween_model"),
        progress=lambda t, msg: progress(86.0 + 6.0 * t, msg),
    )
    frames = _finalize_pose_frames(base, expanded.frames, palette_lock)
    progress(100.0, "")
    cleaned_plan = {
        "id": str(plan.get("id") or ""),
        "label": label,
        "poses": poses,
        "sequence": sequence,
        "frameMs": frame_ms,
        "loop": loop,
    }
    return RecipeResult(
        frames=frames, info=f"{view}, {label}", mode=label, frame_ms=frame_ms, loop=loop,
        meta={"label": label, "custom": True, "custom_plan": cleaned_plan,
              "inbetween": expanded.meta},
    )


def run_motion(recipe: MotionRecipe, ctx, base, prompt: str, params: dict,
               progress: Progress | None = None) -> RecipeResult:
    view, frames = validate_request(recipe, params)
    p = dict(params)
    p["_view"] = view
    p["_frames"] = frames
    fn = HANDLERS[recipe.strategy]
    return fn(ctx, base, prompt, recipe, p, progress)


def recipe_catalog() -> list[dict]:
    """Serializable summary of the motion recipes (for status/docs/tests)."""
    return [
        {
            "id": r.id,
            "views": list(r.views),
            "categories": list(r.categories),
            "frames": list(r.frame_options),
            "default_frames": r.default_frames,
            "frame_ms": r.frame_ms,
            "loop": r.loop,
            "palette_lock": r.palette_lock,
            "needs_model": r.needs_model,
            "experimental": r.experimental,
            "enabled": r.enabled,
            "transforms": list(r.transforms),
            "repaint": r.repaint,
            "description": r.description,
        }
        for r in RECIPES.values()
    ]
