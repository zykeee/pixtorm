# Pixtorm Research Conclusions

This document records the research outcomes that shaped Pixtorm. Experiment scripts, raw outputs, benchmarks, reference repos, and model weights were removed from the repository before open-sourcing; this file keeps the conclusions and the decisions they support.

## 1. Current model stack

| Role | Model | Why it was chosen |
|---|---|---|
| Static sprites + motion | [`ThalisAI/solstice-62m-pixel-art`](https://huggingface.co/ThalisAI/solstice-62m-pixel-art) (62M, Apache-2.0) + `solstice-prism-60m` text encoder (Gemma Terms) + vendored Pixel Art Nodes core (Apache-2.0) | Native 32×32 RGBA sprites, identity-preserving pixel edits, local MPS inference. On an M1 Pro 32GB: ~0.6–1.1s per sprite (student 20-step), ~7–10s per 4–6-frame clip (teacher 30-step Heun). |
| Optional static model | `ihor-umanets/pixelsprite-canvas-v3` (101M, CC BY-NC 4.0) + MiniLM-L12-v2 text encoder | Kept as an optional static fallback; slower (~5s/sprite) and non-commercial weights, but independent generation style. |
| Motion + edit capabilities | `walk` (biped/quadruped), `hop` (slime/blob), `idle` (body/float/flame/liquid/sway), `static`; planner-derived character actions from `motion.plan` (Qwen3 4B MLX local planner + rule fallback) rendered through `motion_recipes.py::custom`; legacy fixed recipes `run`/`jump`/`hurt`/`emote`/`slash`/`cast`/`shoot`/`block` retained for compatibility; `turnaround` view sheets; `expression` sheets | Solstice 62M + Pixel Art Nodes (upstream `v0.4.0-48-g7a409b6`) with legacy deterministic pixel transforms, reference-guided pose keyframes (`pose_keyframes`), optional local planner Qwen3 4B Instruct 2507 MLX 4-bit (`planner_sidecar.py`, Apache-2.0), plus equip Item Mask/Inpaint/Item Extract/Paper Doll and expression/turnaround pipelines. No VFX emitters. |

All model weights are downloaded on demand into `~/.pixtorm/models/`; nothing model-related is bundled in the repository.

## 2. Animation model evaluation (2026-12-25)

Test setup: 5 random subjects (2 characters + 3 items) on Apple M1 Pro 32GB / MPS, no CUDA.

| Candidate | Result | Conclusion |
|---|---|---|
| `evilsocket/alucard` | ❌ no weights | Hugging Face repo unavailable (404), no releases. Not runnable. |
| `Hoopakid/moviepix` | ❌ no weights | Promising pixel-copy design, but official weights not released yet. |
| Wan2.2 I2V + Pixel Animate LoRA / moim-pose / SpriteKiln | ❌ hardware | 14B video stack (~28.6GB fp8 per experts, 80GB VRAM class); not viable on a 32GB M1 Pro. Needs CUDA 16–24GB+ or cloud GPU. |
| `thejagstudio/tessera-anim-small` | ✅ 5/5 text + 2 from_image | 64×64 LPC style, 15 actions/4 directions, ~43s per 9-frame clip. Text mode forces humanoid LPC output; `from_image` preserves humanoid identity reasonably but is limited to LPC-style 64×64 characters. CC BY-NC 4.0. Rejected as a general backend. |
| `Retro-Diffusion/rd-flow-64` | ✅ 5/5 static | Strong 64×64 static generation (~11–21s for 2 images), but text→image only: no reference input and no animation. Non-commercial weights. Not an animation backend. |
| `ihor-umanets/pixelsprite-animgpt-v3` | ✅ runs, quality fail | 39M, 17 human actions, but identity preservation failed badly on generated sprites (knight/ninja). CC BY-NC 4.0. Rejected. |
| Solstice 62M + Pixel Art Nodes | ✅ selected | Only candidate that preserves the input sprite identity, runs locally at 32×32, and supports multiple motions. |

Other surveyed static-only candidates (`azygod/pixelart-50m`, `aretaic/Sprite-Forge-75M-DiT`, `Hypersniper/pixel-sprite-diffusion`, `Pinkstack/LiliPixel-V1`, etc.) were not integrated; Solstice already covered the product need.

**Decision:** use Solstice 62M as the default static + motion engine; keep Sprite Canvas v3 as an optional static model. Do not integrate Tessera / RD Flow / AnimaGPT / Wan2.2 in the current local-first product.

**Follow-up (2026-12-28): local `copy_animator` training pilot rejected.** After the initial evaluation, we trained a local moviepix-style `copy_animator` (4.4M params) on downloaded CC0/CC-BY/CC-BY-NC packs and cached Solstice sprites (external artifacts in a separate local directory; not in repo). Results: pack-domain held-out pixel exact ≈0.90–0.93 and fast local inference (~33 ms CPU for 8 frames, 8.8 MB fp16), but held-out Solstice-domain fidelity was lower (~0.85 same-pixel on walk) and adding 534 Solstice sprites with synthetic deterministic motions (v3–v5) produced clean pixels with mechanically wrong motion — notably the synthetic `side_walk` leg-shear label literally splits the two legs apart, which the model faithfully learned and produced split-leg `run` frames in the app. Mixing all parseable packs (v4/v5: 934 chars, including LuizMelo/GenXIA/TD Heroes/etc.) did not improve the quality ceiling. **Conclusion: do not continue the local small-model + synthetic/heterogeneous data training path as a quality solution; the existing downloaded weights (Tessera-Anim-small, pixelsprite-animgpt-v3, Wan2.2 Pixel Animate, moviepix) were already evaluated and rejected above (quality/hardware/weights unavailable).** Local inference remains the right product direction; achieving hand-drawn pack quality would require clean target-style source art + real hand-authored animation data + a stronger model/training budget (or an external/cloud model), not this local pilot.

## 3. Deprecated approaches

- **Deterministic Rig / AutoRig** (Rust rig + `spec` + vendored rig demos): produced clean results for simple bipeds and rigid items, but was template- and hand-spec-bound, limited to a fixed action library, and weaker for quadruped/organic sprites. Removed in favour of Solstice motions.
- **Qwen3-4B planner POC** (local MLX, JSON keyframe plans): proved that a 4B model can generate valid motion plans without templates (16/16 rendered, ~25–48s per plan), but animation quality was rough (under-articulated limbs, repeated frames) and the deterministic rig limits dominated. Removed with the Rig path.
- **Hybrid SD1.5 / xpixel repaint POC**: deterministic rig draft + local seam repaint did not beat the pure rig for simple bipeds and added latency/complexity. Not worth revisiting without a stronger pixel-capable repaint model.
- **Neural in-betweening POCs** (earlier exploration): small local in-between models did not reach production quality. Dropped for the old rig pipeline. Revisited 2026-12-28 as an optional local frame interpolator between reference-guided key poses with a deterministic fallback and a held-out quality gate (see §5.3).
- **Random prompt generation via LLM**: the product now uses 50 built-in preset prompts (no model call), which is faster, free, and predictable.
- **Pixelsprite Canvas v2**: removed from the model catalog; superseded by v3 and redundant in size/license/quality.

## 4. Engineering findings kept in the codebase

- `engine/py/vendor/solstice_nodes/pixelart/walk.py::rescale`: fixed negative-height slice for hop stretching when the sprite bbox bottom is above the canvas bottom (`bottom = min(base.shape[0], max(nh, y1 + 1 - up)); top = max(0, bottom - nh)`).
- Leg redraw (`method=redraw`) is much heavier than shear: 12 candidate leg redraws with RePaint resampling take ~90s on M1 Pro vs ~7–9s for shear on the same walk. The sidecar now reports per-step progress (20%→90%) during redraw.
- Stage progress is streamed from sidecars via JSON-RPC `notify` messages; the Tauri worker maps them to `job.progress` events.
- Vendored `solstice_nodes/` is synced to `thalismind/comfyui-pixel-art-nodes` commit `7a409b68acd6f99282afbc17b6e1037c22201251` (`v0.4.0-48-g7a409b6`, 2026-12-26). Upstream did **not** fix the hop `rescale` clamp at this commit, so the local fix was re-applied; the local `walk(..., progress=None)` extension is also kept (upstream has no progress hook). Both are documented in `ARCHITECTURE.md` and `engine/py/vendor/README.md`.
- Jump on full-height 32×32 sprites: the mask/pivot implementation was replaced on 2026-12-27 by reference-guided crouch and tucked-air poses (`pose_keyframes`); air frames are translated up by at most 3 px (clamped by the pose's top margin) so the feet lift without clipping the canvas top.
- Motion recipes are dispatched from a data-driven `RECIPES` table (`engine/py/motion_recipes.py`). Legacy `walk/hop/idle/static` keep their exact artifact layout; new actions reuse the same `frame_XX.png` / `strip.png` / `preview.gif` outputs with recipe metadata (`loop`, `experimental`, `palette_lock`, transforms/repaint) in the render result and `sheet.json` plan.

## 5. Local motion recipe decision (2026-12-27)

**Decision:** keep Pixtorm runtime fully offline and local. Do not add cloud providers, Wan / Tessera / AnimaGPT / PixelLab / Retro Diffusion, or new non-permissive model weights. Build the 32×32 multi-action roadmap from the existing Solstice 62M teacher + Prism 60M + vendored Pixel Art Nodes core only: deterministic pixel transforms for timing/geometry plus local Solstice reference attention / FlowEdit / RePaint inpaint for repair, occlusion and expression edits.

Recipe architecture (`engine/py/motion_recipes.py`, `engine/py/recipe_ops.py`):

- Every motion is a `MotionRecipe` entry describing accepted views/categories, frame options/defaults, `frame_ms`, loop flag, palette-lock default, deterministic transforms, repaint strategy, experimental flag and English description. `solstice.animate` dispatches through the registry; the output layout is unchanged.
- `palette_lock` defaults on and snaps every motion frame to the base sprite's own palette. Seeds are deterministic; animate requests carry the selected candidate's `seed` (Library-attached objects use 0).
- `turnaround` uses the source sprite as the frozen front anchor with reference attention; `expression` wraps the upstream expression sheet with a small default subset (`happy`, `sad`, `angry`, `surprised`) and palette snap.

### 5.1 Reference-guided pose keyframes (revision, 2026-12-27)

The first Phase 1 implementation (weapon/arm mask via DiffEdit or a rectangular fallback → inpaint occluded body → rotate the cut-out raster layer around a heuristic pivot) was visually inspected on 16 real renders from the app. **Only `hurt` was usable** (deterministic recoil/flash). The cut-and-rotate actions were broken: the fallback mask covered ~45% of the sprite width, diffedit failed whenever the prompt had no weapon word, inpainting melted capes/bodies, and rotating raster limbs produced detached fragments. Procedural `run` (front) and `jump` (whole-sprite rescale/lift) also read as shuffling/levitating rather than running/jumping.

**Replacement decision:** generate whole key poses with Solstice reference attention instead of cutting and rotating pixels.

- `recipe_ops.pose_keyframes(ctx, base, prompt, poses, seed, window_end=0.6)` inserts pose words before the view phrase (`"a hooded ninja, swinging a sword downward, side view"`), encodes each pose with Prism, and samples a batch with the same seed noise path. Reference attention to the base sprite is active for `t <= 0.6` (the same window used by turnaround), so pose layout forms from the pose words while colours, outfit and details are carried over from the source. Frames are snapped to the base palette, then translated so bbox bottoms match the base baseline and silhouette x-centres align.
- `run` draws two poses (`running, left leg forward` / `right leg forward`) and alternates them; `jump` draws crouch + tucked air poses and builds a 6-frame arc (base, crouch, air up, air lower, crouch, base); `emote` maps the expression selector to an emotion pose (cheer / slump / fists / hands up / etc.) with a 1 px bob; `slash` draws weapon-aware windup → downward swing → follow-through poses (`melee_weapon(prompt)` picks the prompt's weapon word, fallback `sword`); `cast` draws raised-hand + glowing cast poses; `shoot` draws aim + release poses; `block` draws one shield-up guard pose and loops it with a 1 px upper-body bob. `hurt` stays deterministic.
- Visual evidence (experiments in `/var/folders/.../kilo`, not committed): reference-guided poses preserved character identity (same hair, outfit, palette) across front and side sprites and produced readable action semantics for all seven pose-based actions; the selected candidate's seed matched to the sprite's original generation seed gives the cleanest compositions, while seed 0/12345 still produced usable poses with occasional awkward weapon placement.

Real-model observations (2026-12-27 revision, M1 Pro 32GB / MPS, Solstice 62M teacher 30-step Heun, CFG 4, generated 32×32 test sprites; integrated `handle_animate` path, teacher loaded once, timings indicative not benchmarks):

| Action / method | Observed quality | Timing (wall) | Status |
|---|---|---|---|
| `turnaround` (5 views, front anchor, mirror) | Coherent front/back/three-quarter views with distinct silhouettes; palette is not snapped to base (model colours), source sprite preserved as front | ~17.5 s warm engine RPC | Solid local capability |
| `expression` (4 default expressions, reference) | Body/outfit pixels kept exactly (mask+pastes only face); face changes visible on large faces but full-body 4–6 px faces are hard to read | ~30 s for 4 expressions | Experimental |
| `run` (4/6/8 frames, all views) | Two reference-guided running poses alternating at 80 ms; readable run in front and side views (good on robed mage and ninja) | ~8.5 s (2 poses batched) | Solid |
| `jump` (6 frames, front/side) | Crouch → tucked airborne → crouch → base; reads as a real jump; lift clamped to 3 px and canvas top margin | ~8.2 s (2 poses batched) | Solid |
| `hurt` (4 frames, all views) | Deterministic recoil shift + upper-body shear + palette-locked flash; optional expression path | ~0.03 s deterministic (no model forward) | Solid |
| `emote` (4 frames, front/side; 7 expressions) | Reference-guided emotional pose (cheer/slump/fists/hands up/etc.) + 1 px bob; clearly readable without needing a large face | ~6.1 s (1 pose) | Solid |
| `slash` (4 frames, side) | Reference-guided windup, downward swing, follow-through; weapon word from prompt (staff wording yields a readable staff swing); sword added for unarmed prompts | ~16.1 s first call / ~10–11 s later (3 poses batched) | Solid |
| `cast` (4 frames, front/side) | Raised-hand glow and hand-thrust spell pose returning to base | ~8.3 s (2 poses batched) | Solid |
| `shoot` (4 frames, side) | Aiming bow pose and arrow-release pose; bow added when not in prompt; release pose can drop the bow | ~8.5 s (2 poses batched) | Solid |
| `block` (4 frames, front/side, loop) | Shield-up guard pose + 1 px breathing bob; shield added when not in prompt | ~5.9 s (1 pose) | Solid |

Limits recorded honestly: reference-guided poses need a character prompt with a view phrase; outcomes vary with the seed (the selected candidate's seed is forwarded, Library objects use 0 so pose quality can vary); `slash`/`shoot`/`block` may add a weapon/shield when the source prompt lacks one, and weapon wording can change props (staff users receive a staff swing rather than a sword); `shoot` release can drop the bow; `expression` cannot invent a face that is not visible; `turnaround` still does not palette-snap and can lose/detach props on the back view. The old mask/pivot helpers remain in `recipe_ops.py` as unused library wrappers; no action recipe uses them.

### 5.2 Character-derived motion planning + custom motion input (revision, 2026-12-27)

User feedback on the fixed menu: a red fox (quadruped, no gear) was offered `Slash`/`Cast`/`Shoot`/`Block`, and the fixed pose prompts conjured a sword/shield/bow because `SLASH_POSES` fell back to `sword`, `BLOCK_POSES` said "shield", `SHOOT_POSES` said "bow". The menu was global and hardcoded, not derived from the character. Decision: make **which actions fit a character** and **what each action looks like** model/planner-derived, while keeping the reference-guided pose renderer.

**Architecture (B+C):**

- New local planner sidecar `engine/py/planner_sidecar.py` (method `motion.plan`, kind `Planner`). Uses a locally downloaded **Qwen3 4B Instruct 2507 MLX 4-bit** model (`mlx-community/Qwen3-4B-Instruct-2507-4bit`, Apache-2.0, ~2.3 GB, `mlx-lm` runtime on Apple Silicon) with greedy decoding (~10–14 s for 4–5 suggested actions, ~4–5 s for a custom instruction on M1 Pro). No network calls (HF offline env flags; lazy load, persistent sidecar).
- Planner output = `profile` (`species`, `body` in biped/quadruped/winged/blob/serpent/floating/construct, `gear`, `abilities`) + `actions[]` (`id`, `label`, `intent`, `description`, `poses` 3–4 whole-body pose phrases, `sequence` of `"base"` or 1..N up to 12 entries, `frameMs` 60–200, `loop`). Prompts explicitly forbid 2-pose actions and show a 4-pose example. Custom mode returns exactly one action for a free-form instruction (`"pounce forward and bite"`, `"wag tail happily"`).
- Strict normalization in `planner_sidecar.py`: strip JSON fences; ASCII-only text; remove view words from poses; derive profile `gear` from the prompt (and custom instruction) via an equipment regex instead of trusting the model; drop any action that mentions equipment outside the detected gear (fox → no sword/shield/bow/staff); normalize intents; build/clamp sequences to 2–12 frames; one-shot intents force `loop=false` and base start/end; loop defaults use a ping-pong cycle for 3–4 poses (`[1,2,3,2]`, `[1,2,3,4,3,2]`); dedupe ids; infer species/body when the model returns an enum in `species`.
- Deterministic `rules_plan()` fallback (same schema, `source: "rules"`): body-aware + gear-aware presets (fox → Run/Pounce/Tail Wag/Cheer; knight+sword+shield → Run/Slash/Block/Cheer; mage+staff → Run/Cast/Ward/Cheer; bird/blob/serpent/construct variants; custom instruction → single pose + `["base",1,"base"]`). Built-in presets are dense 3–4 key poses (fox Run 3 left/passing/right, Pounce 4 incl. push-off, Tail Wag 3 left/center/right; loops use 3-pose alternating patterns) and sequences stay within 2–12 frames. This keeps suggestions available if the planner model is not downloaded or `mlx-lm`/generation fails.
- New `custom` motion recipe (`engine/py/motion_recipes.py`) renders any planner action: `pose_plan` → `pose_keyframes` → assemble `sequence` (cap 12) from `base`/pose indices → optional in-between expansion; returns `label`, `custom: true`, `custom_plan`, `inbetween` metadata, plan `frameMs`/`loop`. `worker.rs::map_animate` maps it to `actionKey: "custom"`, `custom: true`, `action: label` and forwards `plan.inbetween`; existing `storage.rs` custom-action logic creates a stable `custom-<slug>-<hash>` folder and Library shows the label.
- Frontend UI: Step 03 for characters shows **Suggested motions** (auto-requested on candidate select / Library attach; skeleton chips while planning; AI vs rule source label), a **custom motion input** (planned on demand), and a separate **Basic actions** row (`walk`/`hop`/`idle`/`hurt`/`turnaround`/`expression`). Fixed character chips `run/jump/emote/slash/cast/shoot/block` are no longer shown as a global menu; legacy recipes remain in the engine for saved actions/compatibility.

**Evidence (2026-12-27, local Qwen3 4B 4-bit + rule fallback, M1 Pro):**

- Fox (`a red fox with a white-tipped tail`, side): LLM suggested Pounce / Tail Wag / Sit Down / Run / Stand and Gaze (plus `profile.gear=[]`, `abilities=["pounce","bite","tail wag"]`); no action or pose mentions sword/shield/bow/staff. Rules fallback yields Run / Pounce / Tail Wag / Cheer with the same constraint. `Pounce` renders 4 frames (`base → crouch → leap+jaws open → base`, `frameMs 110`, `loop false`) on a real fox sprite; visually readable and palette-locked (~16.8 s including Solstice load/teacher sample).
- Mage (`a young mage in blue robes holding a glowing staff`, front): LLM suggested Cast Spell / Float / Wave Staff / Defend (staff-based ward, no shield). Knight (`knight holding a sword and shield`, side): Draw Sword / Block / Shield Bash / Stand Guard (gear detected = shield+sword).
- Custom instruction fox `"pounce forward and bite"`: one action, 3 poses, sequence `base,1,2,3,base`, ~4.4 s; `"wag tail happily"`: 3 poses, loop, ~4.8 s.
- Planner validation unit tests (model-free) cover gear detection, forbidden equipment drop, sequence normalization, rules fallback, non-ASCII cleanup (`engine/py/test_planner.py`).

**Note on the previous Qwen planner:** AGENTS/RESEARCH previously removed the old Qwen **rig planner** (it drove rigid AutoRig templates and produced rough keyframe specs). This is a different role: a local semantic choreography planner that outputs reference-guided pose phrases for Solstice; the old Rig/planner files remain removed. The planner model is a new optional catalog entry (`planner/qwen3-4b-instruct-2507-4bit`) with Apache-2.0 license; it is downloaded explicitly through Models (HF cache import supported) and the app still works without it via rule fallback.

Limits: planner quality depends on the local LLM; suggestions are 4–5 per character and typically omit some desired actions (users can use custom input or basic actions); custom instruction output is one-shot/loop per model with no guarantee of exact frame count; pose rendering still uses the sprite seed (Library objects seed 0); planning latency ~5–15 s; character-only; custom action labels are English model text; no new end-to-end action model (moviepix etc.) is included.

### 5.3 Densified pose chains + local in-between frames (revision, 2026-12-28)

- **3–4 key poses**: planner `SYSTEM_PROMPT` now demands 3–4 whole-body key poses (never 2, max 4) with a clear progression and 2–12 sequence entries; rule fallback presets updated to 3–4 poses (fox Run 3, Pounce 4 incl. push-off, Tail Wag 3; all body/gear presets). `motion_recipes._custom` sequence cap raised from 8 to 12.
- **Real Qwen3 validation** (local `~/.pixtorm/models/planner/qwen3-4b-instruct-2507-4bit`, MPS, M1 Pro): fox side (5 actions, 4 poses each, e.g. Pounce `base,1,2,3,4,base`, ~18.9 s cold), mage front (5 actions, 4 poses each, ~14.7 s), knight side (4 actions, 4 poses each, ~14.3 s). All actions returned 4 poses after the prompt rewrite; no action regressed to 2 poses.
- **In-between frames** (`engine/py/inbetween.py`): inserts 1–2 frames between consecutive different keyframes for `custom`/planned actions within a 12-frame budget (one-shot base start/end preserved; loop seam interpolated after the last frame; `frame_ms` unchanged so duration grows; duplicate consecutive frames skipped). Safety net: every in-between frame (and every pose/custom frame) is snapped to the base palette when palette lock is enabled and aligned to the base baseline/x-centre.
  - Deterministic fallback (no model): nearest-neighbour bbox morph of both keyframes into the linearly interpolated silhouette bbox + `t` colour blend + palette snap + alignment. Never invents colours/off-palette pixels; limits: no articulation inference, so large pose changes show ghosting/double exposure.
  - Optional neural model: compact UNet 9→4 channels, 32x32, 699,388 params, MPS/CPU, single deterministic forward per transition, loaded only from `~/.pixtorm/models/inbetween/inbetween-32/model.pt` (or `PIXTORM_INBETWEEN_MODEL`); never bundled, not in the Models catalog. `engine/py/train_inbetween.py` trains from local sprites/render frames only; `auto` uses it only when `meta.json` `default_enabled` is true (`inbetween: "neural"` opts in explicitly, `off` disables).
  - `auto` quality gate (2026-12-28, after visual review): in-between frames ghost/smear on large real articulated pose changes (fox Pounce contact sheet), so `auto` now skips any transition whose opaque-union pixel change exceeds `AUTO_MAX_CHANGE=0.35` and keeps a clean hard key-pose cut there; small-delta/smooth transitions still get interpolated. Explicit `deterministic`/`neural` modes bypass the gate for experiments. `inbetween` metadata reports `skipped_transitions` when frames were skipped.
- **Training/eval evidence** (seed 7, 699,388 params; MPS, 60 epochs, 80.9 s; 1,350 training triplets = 1,200 synthetic smooth transforms from 160 local cache sprites + 150 cached render triplets; held-out 160 synthetic + 65 render triplets; contact sheets written to `/var/folders/.../T/pixtorm-inbetween-eval/contact-{synthetic,render}.png` and not committed):
  - Synthetic held-out (n=160, pixel MAE / silhouette IoU / palette fraction): repeat-A baseline 0.0701 / 0.7932 / 1.0; deterministic bbox morph 0.0576 / 0.8489 / 1.0; neural 0.0434 / 0.9022 / 1.0 (raw neural before snap only 0.0009 palette fraction, showing the palette lock is essential). Neural beats the deterministic fallback clearly here.
  - Cached render key-pose triplets (n=65, note: frames are key poses, not true interpolations): baseline 0.0659 / 0.7851 / 1.0; deterministic 0.0716 / 0.7894 / 1.0; neural 0.0659 / 0.7865 / 1.0. Neural matches the repeat baseline and beats the fallback on pixel MAE, but gains on real key-pose transitions are marginal; both in-between methods show ghosting/smearing on large real pose changes (contact sheet inspected), so the neural model is best treated as an optional smooth-transform interpolator, with the quality gate keeping it opt-in if retraining ever makes it worse than the fallback.
- **Real custom render** (cached Solstice fox `sprite-1798380963226-17-11000-00.png`, Pounce 4 poses `base,1,2,3,4,base`, frame_ms 100): `inbetween=off` → 6 frames, 600 ms, ~17.8 s cold (model load + 4 pose draws); `deterministic` → 12 frames, 1200 ms, ~12.3 s warm; `auto` (neural, 6 inserted across 5 transitions) → 12 frames, 1200 ms, ~12.4 s warm. All 12 frames remained palette fraction 1.00 and base baseline bottom row 27; centres within ±0.5 px (integer grid parity). In-between overhead is sub-100 ms for 6 frames cold-model-cached; pose generation dominates latency.

## 6. Static asset Packs (revision, 2026-12-28)

**Decision:** add a local-first **Packs** module under Create that plans a themed set of 12–16 static 32×32 sprites from a world paragraph and generates them in parallel, reusing only the existing local stack (no new weights): Qwen3 4B planner sidecar (`pack.plan`) + Solstice 62M/Prism (batched `pack.generate`), with Sprite Canvas v3 as the sequential fallback when it is the active static model.

- **Fixed taxonomy + category reuse**: types `character`, `animal`, `monster`, `item`, `weapon`, `armor`, `consumable`, `prop`, `plant`, `building`, `background`, `terrain`, `effect`, `vehicle`, `icon`; code validates every type (`pack_common.py`, Rust storage) and maps to existing engine categories (`character/animal/monster → character`; `building/background/terrain → scene`; rest `item`). `packType` is stored separately on objects for grouping.
- **Planner validation**: `PACK_SYSTEM_PROMPT` asks for 12–16 assets with consistent world style, English visual prompts and view suffixes; validation strips non-ASCII, maps aliases/keyword-infers types (rejects unresolved), dedupes ids, clamps to ≤16 and tops up from rules to ≥12. Deterministic `rules_pack_plan()` (winter/forest/dungeon/ocean/village themes, 15 assets = one per type) keeps the UI working without the planner model (`source: "rules"`).
- **Parallel generation**: real batching inside the persistent Solstice sidecar, not concurrent RPCs. Prompts are encoded in one Prism batch (`encode_many`), assets are grouped into batches with ≤ `batch_size` candidate rows (default 8 = 2 assets × 4), per-row conditioning + deterministic noise are stacked into one `sampling.sample(shape=(rows,4,32,32))` forward, and failed batches split/retry recursively so per-asset errors do not abort the rest. Progress notifications include optional `asset_id`/`asset_status` (`queued|generating|done|error`) forwarded by the engine/worker/frontend. Sprite Canvas v3 fallback loops assets sequentially in one call with the same result shape.

**Measured evidence (M1 Pro 32GB / MPS, local models, temp PIXTORM_HOME, artifacts in `/var/folders/.../T/kilo/pack-e2e`, not committed):**

- Sample world: *"A snowbound frontier village of timber lodges, frozen lakes and hardy rangers, with frost magic, old stone ruins and traders surviving under the northern lights."*
- `pack.plan` (Qwen3 4B MLX 4-bit, cold sidecar): **21.26 s** → `source: llm`, pack `"Frostfall Village"`, 14 valid assets, all taxonomy types valid (`character×2`, `item×5`, `building×2`, `terrain×1`, `effect×2`, `animal×1`, `plant×1`, `vehicle×1`, `weapon×1`; note LLM chose 2 `building` rows and 0 `background`), prompts English with view suffix.
- `pack.generate` 14 assets × 4 candidates = 56 sprites (Solstice, `batch_size=8`, 7 batches):
  - cold wall (includes model load): **34.94 s** (sidecar timing 34.05 s)
  - warm wall (same engine/model loaded): **27.40 s** (sidecar timing 27.40 s; a second warm run measured 28.49 s)
  - sequential baseline in a fresh engine: 14 × `sprite.generate` (n=4) = **57.33 s** (first call 10.24 s incl. load, warm 3.60–3.65 s per asset). Same-work warm comparison: 3.62 s/asset sequential vs ~0.49 s/asset equivalent in batched pack (14×4 over 27.4 s) ≈ **1.85×**; end-to-end cold vs sequential ≈ **1.64×**; warm pack vs sequential ≈ **2.09×** (sequential includes its model load).
  - warm batch-size sweep (same engine): `batch_size=4` 32.34 s (14 batches), `8` 28.49 s (7), `16` 27.00 s (4). Default stays 8 for lower memory risk; 16 gives only ~5% more on M1 Pro.
  - per-asset notifications arrived grouped by batch (2 assets at a time), all 14 assets reached `generating → done`, 56 candidate PNGs written.
- **Visual inspection** of the 14×4 contact sheet (`pack-e2e/pack_contact_sheet.png`): coherent cold blue/white winter palette across the row; fighters (`Frost Ranger`), creatures, lodge/ruin/lake/tile, compass, hat, flower, sled read clearly at 32×32; `Snow Bear` candidate 2 reads somewhat panda-like; `Northern Lights` effect is an abstract green/purple glow; `Frozen Lake` variants look like icy pools/rings; sled variants vary in harness/dog presence. Quality is usable for a static pack, with the usual abstractness caveat for effects/terrain.
- Sprite Canvas v3 fallback (`pack.generate`, 2 assets × 2 candidates) ran correctly via temp active.json: both assets done, `parallel: false`, model load ~4.9 s, same result shape; progress events throttled.

Limits/deferred: Packs are static-only (no motion inside Packs; saved assets can generate motion later via Library); no generation/refinement cancel (sidecar RPC synchronous); per-asset generation uses the selected candidate seeds derived from base seed; refinement updates `source.png`/prompt/view only and leaves category/name/pack membership; no download/catalog changes.

## 7. License notes

- Solstice 62M: Apache-2.0.
- Solstice Prism 60M: Gemma Model Derivatives (Gemma Terms).
- Pixel Art Nodes: Apache-2.0 (LICENSE/NOTICE retained in `engine/py/vendor/solstice_nodes/`; synced to upstream `v0.4.0-48-g7a409b6` / `7a409b68`, 2026-12-26).
- `pixelsprite` code: Apache-2.0 (LICENSE retained in `engine/py/vendor/pixelsprite/`).
- Sprite Canvas v3 and other Pixelsprite model weights: CC BY-NC 4.0 (research/non-commercial).
- MiniLM-L12-v2 text encoder: Apache-2.0.
- Qwen3 4B Instruct 2507 MLX 4-bit (`mlx-community/Qwen3-4B-Instruct-2507-4bit`): Apache-2.0; optional local motion planner downloaded through Models. `mlx-lm` runtime is MIT (installed as a Python dependency, not vendored).

Models are not redistributed in this repository; users download them explicitly from the Models page and must follow their respective licenses.
