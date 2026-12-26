# Pixtorm Research Conclusions

This document records the research outcomes that shaped Pixtorm. Experiment scripts, raw outputs, benchmarks, reference repos, and model weights were removed from the repository before open-sourcing; this file keeps the conclusions and the decisions they support.

## 1. Current model stack

| Role | Model | Why it was chosen |
|---|---|---|
| Static sprites + motion | [`ThalisAI/solstice-62m-pixel-art`](https://huggingface.co/ThalisAI/solstice-62m-pixel-art) (62M, Apache-2.0) + `solstice-prism-60m` text encoder (Gemma Terms) + vendored Pixel Art Nodes core (Apache-2.0) | Native 32×32 RGBA sprites, identity-preserving pixel edits, local MPS inference. On an M1 Pro 32GB: ~0.6–1.1s per sprite (student 20-step), ~7–10s per 4–6-frame clip (teacher 30-step Heun). |
| Optional static model | `ihor-umanets/pixelsprite-canvas-v3` (101M, CC BY-NC 4.0) + MiniLM-L12-v2 text encoder | Kept as an optional static fallback; slower (~5s/sprite) and non-commercial weights, but independent generation style. |
| Motion capabilities | `walk` (biped/quadruped), `hop` (slime/blob), `idle` (body/float/flame/liquid/sway), `static` | Solstice/Pixel Art Nodes coverage. No `slash` / `cast` / `dodge` / `jump` / VFX emitters yet. |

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

## 3. Deprecated approaches

- **Deterministic Rig / AutoRig** (Rust rig + `spec` + vendored rig demos): produced clean results for simple bipeds and rigid items, but was template- and hand-spec-bound, limited to a fixed action library, and weaker for quadruped/organic sprites. Removed in favour of Solstice motions.
- **Qwen3-4B planner POC** (local MLX, JSON keyframe plans): proved that a 4B model can generate valid motion plans without templates (16/16 rendered, ~25–48s per plan), but animation quality was rough (under-articulated limbs, repeated frames) and the deterministic rig limits dominated. Removed with the Rig path.
- **Hybrid SD1.5 / xpixel repaint POC**: deterministic rig draft + local seam repaint did not beat the pure rig for simple bipeds and added latency/complexity. Not worth revisiting without a stronger pixel-capable repaint model.
- **Neural in-betweening POCs**: small local in-between models did not reach production quality. Dropped.
- **Random prompt generation via LLM**: the product now uses 50 built-in preset prompts (no model call), which is faster, free, and predictable.
- **Pixelsprite Canvas v2**: removed from the model catalog; superseded by v3 and redundant in size/license/quality.

## 4. Engineering findings kept in the codebase

- `engine/py/vendor/solstice_nodes/pixelart/walk.py::rescale`: fixed negative-height slice for hop stretching when the sprite bbox bottom is above the canvas bottom (`bottom = min(base.shape[0], max(nh, y1 + 1 - up)); top = max(0, bottom - nh)`).
- Leg redraw (`method=redraw`) is much heavier than shear: 12 candidate leg redraws with RePaint resampling take ~90s on M1 Pro vs ~7–9s for shear on the same walk. The sidecar now reports per-step progress (20%→90%) during redraw.
- Stage progress is streamed from sidecars via JSON-RPC `notify` messages; the Tauri worker maps them to `job.progress` events.

## 5. License notes

- Solstice 62M: Apache-2.0.
- Solstice Prism 60M: Gemma Model Derivatives (Gemma Terms).
- Pixel Art Nodes: Apache-2.0 (LICENSE/NOTICE retained in `engine/py/vendor/solstice_nodes/`).
- `pixelsprite` code: Apache-2.0 (LICENSE retained in `engine/py/vendor/pixelsprite/`).
- Sprite Canvas v3 and other Pixelsprite model weights: CC BY-NC 4.0 (research/non-commercial).
- MiniLM-L12-v2 text encoder: Apache-2.0.

Models are not redistributed in this repository; users download them explicitly from the Models page and must follow their respective licenses.
