# pixtorm-engine (Pixtorm Rust Worker)

**Local-first pixel art studio. Fully offline.**

Local-only Rust stdio worker for Pixtorm. Speaks line-delimited JSON-RPC 2.0 on stdin/stdout and lazily spawns persistent Python model sidecars.

## Methods

Actively used by the Pixtorm UI:

- `engine.status` — worker metadata and Solstice model availability.
- `sprite.generate` — routes by `models/active.json`:
  - active `solstice-62m-pixel-art` → `engine/py/solstice_sidecar.py` (Solstice student 20-step + Prism 60M)
  - active `pixelsprite-canvas-v3` → `engine/py/sprite_sidecar.py` (Sprite Canvas v3 + MiniLM)
- `motion.plan` — local character motion planner (`engine/py/planner_sidecar.py`):
  - params: `prompt` (description without view suffix), `category` (`character`), `view` (`front|side|back`), optional `instruction` (custom motion text), `model_dir` (resolved from `PIXTORM_PLANNER_MODEL` or `~/.pixtorm/models/planner/qwen3-4b-instruct-2507-4bit`; empty → rules fallback), `job_id`
  - returns `{source: "llm"|"rules", profile: {species, body, gear, abilities}, actions: [{id, label, intent, description, poses, sequence, frameMs, loop}], timingMs}`; custom instruction returns exactly one action
  - planner model: Qwen3 4B Instruct 2507 MLX 4-bit (`mlx-community/Qwen3-4B-Instruct-2507-4bit`, Apache-2.0) via `mlx_lm`; prompt targets 3–4 key poses and 2–12 sequence entries; validation drops invented equipment, strips view words from poses, clamps sequences 2–12 frames and frameMs 60–200; deterministic `rules_plan()` fallback (body/gear aware, 3–4 poses per built-in action) when the model/runtime is unavailable
- `pack.plan` — static asset pack planner (same `planner_sidecar.py` sidecar/model):
  - params: `world` (required paragraph), `job_id`; `model_dir` same resolution as `motion.plan` (empty → rules)
  - returns `{source: "llm"|"rules", name, description, world, assets: [{id, name, type, category, prompt, view}], timingMs}` with 12–16 assets; fixed taxonomy `character/animal/monster/item/weapon/armor/consumable/prop/plant/building/background/terrain/effect/vehicle/icon`; validation strips non-ASCII, maps/rejects invalid types, dedupes ids, ensures view suffix, clamps 12–16 (fills from rules when the LLM returns fewer), maps category (`character/animal/monster → character`, `building/background/terrain → scene`, rest `item`); deterministic themed `rules_pack_plan()` returns 15 assets (one per taxonomy type) with consistent style prompts when the model/runtime fails
- `pack.generate` — batched static pack generation (4 candidates per asset by default):
  - params: `assets` (`[{id, prompt, category, view}]`, max 32), `n` (1–8, default 4), `seed`, `batch_size` (default 8 candidate rows), `job_id`
  - routes like `sprite.generate`: Solstice sidecar by default (real batched forward: multiple assets × candidates stacked with per-row Prism conditioning and seeded noise; failed batches split recursively so per-asset errors do not abort the pack), Sprite Canvas v3 otherwise (sequential per asset inside one call)
  - returns `{assets: [{id, status: "done"|"error", candidates: [{id, index, seed, path, width, height, category, view}], error}], model, timing_ms, parallel, batch_size, batches, candidates_per_asset}`; progress notifications include optional `asset_id` and `asset_status` (`queued|generating|done|error`) forwarded through `job.progress` as `asset_id`/`status`
- `solstice.animate` — Solstice 62M teacher (30-step Heun) + Prism + vendored Pixel Art Nodes, dispatched through `engine/py/motion_recipes.py`:
  - legacy motions: `walk` / `hop` / `idle` / `static` (unchanged artifact layout and metadata behavior)
  - local recipes: `run`, `jump`, `hurt`, `emote`, `slash`, `cast`, `shoot`, `block` — `run`/`jump`/`emote`/`slash`/`cast`/`shoot`/`block` draw reference-guided key poses (`recipe_ops.pose_keyframes`, reference attention `window_end` 0.6, palette lock, baseline alignment) and assemble them locally; `hurt` is a deterministic pixel transform. These remain for compatibility/saved actions; Create shows planner actions instead
  - `custom` recipe: accepts `pose_plan` (`poses` 1–4, `sequence` of `"base"`/1..N up to 12, `frameMs` 60–200, `loop`, `label`/`id`), renders poses with `pose_keyframes`, aligns/palette-locks keyframes, optionally inserts 1–2 in-between frames between consecutive different frames within a 12-frame budget (`inbetween`: `auto|off|deterministic|neural`, default `auto`; `inbetween_model` optional path), returns `label`, `custom: true`, `custom_plan`, `inbetween` metadata (`method`, `model`, `inserted`, `transitions`); worker maps to actionKey `custom`. `frame_ms` stays unchanged, so duration grows with inserted frames
  - params: `sprite_path|sprite_id`, `prompt`, `category`, `view`, `frames`, `facing`, `method` (`shear|redraw`), `kind` (`auto|biped|quadruped`), `idle_mode` (`auto|body|float|flame|liquid|sway`), `palette_lock` (default `true`), `expression`, `repair`, `window_end`, `seed`, `pose_plan`, `inbetween`, `inbetween_model`, `out_dir` (legacy accepted-but-unused: `mask_path`, `query_caption`, `smear`, `pivot`)
  - writes `frame_XX.png` (32px), `strip.png` (192px frames, 4px gap), `preview.gif` (192px transparent, per-recipe `frame_ms`; legacy 120ms); returns frame_count / frame_ms / duration_ms / info / mode / timing_ms / loop / experimental / palette_lock / recipe (+ views metadata where applicable)
- `solstice.turnaround` — local character view sheet from the source sprite as front anchor:
  - params: `sprite_path|sprite_id`, `prompt`, `views` (default `front,left,right,back,three-quarter`), `window_end` (0.6), `mirror` (true), `reroll`, `frame_ms` (350), `seed`, `out_dir`
  - returns the same frame/strip/GIF artifact layout plus `views` / `labels`; `motion: "turnaround"`, action key `turnaround`
- `solstice.expression` — local expression sheet preserving body/outfit/palette:
  - params: `sprite_path|sprite_id`, `prompt`, `expressions` (default `happy,sad,angry,surprised`), `method` (`reference|inpaint|flowedit`), `head_fraction`, `threshold`, `palette_snap` (true), `frame_ms` (350), `seed`, `out_dir`
  - returns the same artifact layout plus `expressions` / `face_pixels`; `motion: "expression"`, action key `expression`
- `job.cancel` — synchronous worker, returns `false` (model calls are not interruptible).

Progress is streamed via sidecar notifications (`{"notify":{"stage":...,"percent":0..100,"message":...}}`), including per-step updates during leg-redraw animation. Pack notifications may also include `asset_id` and `asset_status`; the engine forwards them on `job.progress` params as `asset_id`/`status` (both optional in `EngineEvent`).

## Sidecars

Python runtime packages are listed in `engine/requirements.txt` (`torch`, `numpy`, `Pillow`, `scipy`, `safetensors`, `huggingface_hub`, `transformers`, and `mlx-lm` on macOS arm64 for the optional local motion planner). Create a repo-root `.venv-sprite` and install them to get automatic sidecar discovery.

| Kind | Script | Interpreter discovery |
|---|---|---|
| `Sprite` | `engine/py/sprite_sidecar.py` | `PIXTORM_SPRITE_PYTHON` → `.venv-sprite/bin/python` → `$HOME/ComfyUI/.venv/bin/python` → `python3` |
| `Solstice` | `engine/py/solstice_sidecar.py` | `PIXTORM_SOLSTICE_PYTHON` → same fallbacks |
| `Planner` | `engine/py/planner_sidecar.py` | `PIXTORM_PLANNER_PYTHON` → same fallbacks |

Vendored Python packages (Apache-2.0) live in `engine/py/vendor/`:

- `pixelsprite/` — sprite generation package (model weights are CC BY-NC 4.0, downloaded separately).
- `solstice_nodes/pixelart/` — core of ComfyUI Pixel Art Nodes with `configs/`, LICENSE and NOTICE, synced from upstream `thalismind/comfyui-pixel-art-nodes` commit `7a409b68acd6f99282afbc17b6e1037c22201251` (`v0.4.0-48-g7a409b6`, 2026-12-26). Includes `turnaround.py`, `expressions.py`, `equip.py`, `palette.py`, `edit.py`, `idle.py`, `walk.py`. No ComfyUI runtime is required by the standalone sidecar.
  - Local bug fix in `pixelart/walk.py::rescale`: clamp `bottom` to canvas height and `top = max(0, bottom - nh)` so `hop` does not crash when a sprite bbox does not touch the bottom row. Verified missing upstream as of the synced commit; re-applied locally.
  - Local extension in `pixelart/walk.py::walk`: optional `progress` callback wired to the vendored redraw `equip.inpaint` callback (upstream does not expose it) so leg-redraw progress streams from 20%→90%.

Sidecar-local Python modules (MIT, in `engine/py/`):

- `motion_recipes.py` — data-driven `RECIPES` registry (`views`, `categories`, `frame_options`, `default_frames`, `frame_ms`, `loop`, `palette_lock`, `transforms`, `repaint`, `experimental`, description) and dispatch for `solstice.animate`.
- `recipe_ops.py` — deterministic pixel transforms (shift/lean/tilt/flash/glow/snap/align) plus pose helpers (`pose_keyframes`, `pose_prompt`, `melee_weapon`) and reusable local wrappers for Pixel Art Nodes equip helpers (Item Mask, Inpaint, Item Extract, Paper Doll, expression sheet, turnaround). The action recipes use `pose_keyframes` rather than cutting/rotating raster limbs.
- `planner_sidecar.py` — local motion planner (`motion.plan`): Qwen3 4B Instruct MLX 4-bit when the planner model and `mlx_lm` are available (greedy JSON plan of profile + 4–5 character-appropriate actions with 3–4 key poses each, or one custom action), with strict validation (gear from prompt only, no invented equipment, view words stripped, sequences clamped 2–12 frames, frameMs 60–200) and a deterministic character-aware `rules_plan()` fallback (3–4 poses per built-in action) when the model is missing/fails. Also handles `pack.plan` (`PACK_SYSTEM_PROMPT` + `normalize_pack_plan` + themed `rules_pack_plan` fallback): plans 12–16 static pack assets on the fixed taxonomy with English 32×32 visual prompts and view suffix.
- `pack_common.py` — shared pack taxonomy (`PACK_TYPES`, `PACK_TYPE_ALIASES`, `pack_category`, `default_view`), type inference, and pure batching helpers (`batch_assets`, `split_batch`) used by Solstice pack generation and model-free tests.
- `inbetween.py` — local in-between frame generation for custom/planned motions: deterministic bbox-morph + colour-blend fallback (no model, palette-locked + aligned), optional compact 32x32 neural model (<=2M params, MPS/CPU, single deterministic forward) loaded from `~/.pixtorm/models/inbetween/inbetween-32/model.pt` or `PIXTORM_INBETWEEN_MODEL`, budgeted 1–2 frames per transition within 12 frames, loop seam support, `auto` delta gate (skip transitions with >0.35 opaque-union change to avoid ghosting on large pose changes), and `inbetween` metadata (`method`, `model`, `inserted`, `transitions`, optional `skipped_transitions`).
- `train_inbetween.py` — local training/evaluation script for the optional neural model: builds triplets from `~/.pixtorm/cache/sprites` smooth transforms and `~/.pixtorm/cache/render` sequences, caps wall time, saves checkpoint + `meta.json` (metrics, `default_enabled`) under `~/.pixtorm/models/inbetween/inbetween-32/`, writes contact sheets to temp. Never bundles weights.
- `solstice_sidecar.py` motion: fixed legacy recipes (`walk`/`hop`/`idle`/`static`/`run`/`jump`/`hurt`/`emote`/`slash`/`cast`/`shoot`/`block`) plus `custom` (renders a planner `pose_plan` through `pose_keyframes`, assembles its `sequence`, then optionally inserts in-between frames); the Create UI for characters shows custom motion input plus the basic action chips instead of the fixed character menu (automatic planner suggestions and the CopyAnim pilot were removed). Static pack generation (`pack.generate`) batches assets/candidates into bounded Solstice forward passes (`batch_assets`), encodes prompts in one Prism batch (`encode_many`), stacks conditioning per row and uses per-row seeded noise; failed batches are split and retried per asset.
- `test_recipes.py` — model-free unit tests for the registry and deterministic helpers (`python -m unittest discover -s engine/py -p 'test_*.py'`).
- `test_planner.py` — model-free unit tests for planner normalization, gear detection/forbidden-equipment rejection, sequence clamping (2–12), rules fallback (3–4 poses) and custom instructions.
- `test_pack.py` — model-free tests for pack taxonomy/category mapping, type normalization/inference, batching helpers, rules pack plan validity/determinism, LLM pack plan validation (clamp 12–16, dedupe ids, invalid type rejection, ASCII/view suffix) and `pack.plan` rules fallback.
- `test_inbetween.py` — model-free tests for in-between budget/expansion, deterministic fallback validity (palette/alpha/baseline), loop seams, flag off behavior, custom recipe safety net, plus an optional neural checkpoint smoke test.

Model locations (override root with `PIXTORM_HOME`):

```text
~/.pixtorm/models/
├── active.json                                   # {"sprite":"solstice-62m-pixel-art"}
├── sprite/solstice-62m-pixel-art/
│   └── pytorch/d62-1211/bf16/{teacher,student-20-step}.safetensors
├── sprite/pixelsprite-canvas-v3/                 # config/model/palette
├── text/
│   ├── solstice-prism-60m/                       # config/model/tokenizer (Gemma Terms)
│   └── minilm-l12-v2/                            # MiniLM for Sprite Canvas v3
└── inbetween/inbetween-32/                       # optional locally trained model.pt + meta.json (never bundled/downloaded)
```

Downloads are managed by `app/src-tauri/src/models.rs` through `engine/py/model_manager.py`: probes `huggingface.co` then `hf-mirror.com` (override `PIXTORM_HF_ENDPOINT` / `PIXTORM_HF_ENDPOINTS`), streams JSON progress, and supports `allow_patterns`.

## Protocol

Line-delimited JSON-RPC 2.0. Requests use `sprite_path` or `sprite_id` (resolved to `~/.pixtorm/cache/sprites/<id>.png`) and optional `job_id`. Notifications match `EngineEvent` in `app/src-tauri/src/engine/protocol.rs`:

```json
{"jsonrpc":"2.0","method":"job.progress","params":{"event":"job.progress","job_id":"...","stage":"Generating motion","percent":50}}
```

Pack progress notifications additionally carry optional `asset_id` and `status` (`queued|generating|done|error`):
`{"event":"job.progress","job_id":"...","stage":"Generating pack","percent":18,"message":"ranger-backpack done","asset_id":"ranger-backpack","status":"done"}`.

followed by `job.done` or `job.error` and the matching response `{"jsonrpc":"2.0","id":N,"result":...}`.

```bash
printf '%s\n' \
  '{"jsonrpc":"2.0","id":1,"method":"engine.status","params":{}}' \
  '{"jsonrpc":"2.0","id":2,"method":"sprite.generate","params":{"prompt":"a knight in red armor, side view","n":2,"seed":55,"category":"character","view":"side","job_id":"g1"}}' \
  '{"jsonrpc":"2.0","id":3,"method":"solstice.animate","params":{"sprite_id":"<id>","prompt":"a knight in red armor, side view","category":"character","view":"side","motion":"walk","frames":4,"job_id":"a1"}}' \
  '{"jsonrpc":"2.0","id":4,"method":"solstice.turnaround","params":{"sprite_id":"<id>","prompt":"a knight in red armor, front view","job_id":"t1"}}' \
  '{"jsonrpc":"2.0","id":5,"method":"solstice.expression","params":{"sprite_id":"<id>","prompt":"a knight in red armor, front view","expressions":["happy","angry"],"job_id":"e1"}}' \
  | engine/target/release/pixtorm-engine
```

Pack example (plan then generate all assets × 4 candidates; omit/blank `model_dir` → rules fallback):

```bash
printf '%s\n' \
  '{"jsonrpc":"2.0","id":1,"method":"pack.plan","params":{"world":"A snowbound frontier village with timber lodges and frost magic","job_id":"p1"}}' \
  '{"jsonrpc":"2.0","id":2,"method":"pack.generate","params":{"assets":[{"id":"frost-ranger","prompt":"a hooded ranger in a fur-trimmed winter cloak, front view","category":"character","view":"front"},{"id":"snow-lodge","prompt":"a snowy timber lodge, front view","category":"scene","view":"front"}],"n":4,"seed":123,"batch_size":8,"job_id":"p2"}}' \
  | engine/target/release/pixtorm-engine
```

## Build / run

```bash
source "$HOME/.cargo/env"
cd engine && cargo build --release
./target/release/pixtorm-engine
```

End-to-end test (from `app/src-tauri`, requires local Solstice models):

```bash
cargo test --lib engine::worker::tests::real_solstice_end_to_end -- --ignored
```
