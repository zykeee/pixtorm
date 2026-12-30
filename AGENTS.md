# AGENTS.md

Guide for coding agents and contributors working on Pixtorm.

> Default language for code, comments, commit messages, docs, and protocol/status/error strings is **English**. Chinese is allowed only in localized UI copy (`app/src/lib/i18n.svelte.ts` `zh` dictionary) and Chinese documentation files (e.g. `README.zh-CN.md`). Do not add new Chinese defaults elsewhere.

## Read First

1. `ARCHITECTURE.md` — system layers, data flows, storage schema, engine protocol, extension points.
2. `RESEARCH.md` — why the current model stack (Solstice 62M + Prism + Pixel Art Nodes) was chosen and which approaches (Rig, old Qwen rig planner, hybrid, earlier neural in-between POCs, etc.) were removed or revisited (§5.3 optional local in-between model + deterministic fallback).
3. `README.md` — quickstart, env vars, supported motions, limits.
4. `THIRD_PARTY_NOTICES.md` / `LICENSE` — MIT code vs model/third-party licenses.
5. `app/README.md` and `engine/README.md` — layer-specific behavior and commands.

## Repository Layout

```text
app/                 Tauri 2 + Svelte 5 + TypeScript desktop UI
engine/              Rust worker (pixtorm-engine) + Python model sidecars
ARCHITECTURE.md      System architecture and data flows
AGENTS.md            This playbook
RESEARCH.md          Research conclusions (model choices + deprecated approaches)
README.md            Project overview (English default)
README.zh-CN.md      Chinese translation
```

Everything else (experiments, scripts, outputs, notes, sample assets, Rig/Planner legacy code) was intentionally deleted before open-sourcing. Do **not** recreate those directories or reintroduce removed features.

## Commands

```bash
# Frontend (from app/)
pnpm check               # svelte-check, must be 0 errors / 0 warnings
pnpm build               # Vite production build
pnpm tauri dev           # desktop app (needs engine built)

# Tauri backend (from app/src-tauri/)
cargo test               # unit tests (currently 23 passed, 1 ignored)
cargo test --lib engine::worker::tests::real_solstice_end_to_end -- --ignored   # requires local models + release engine (~14s)

# Engine worker (from engine/)
cargo build --release    # produces engine/target/release/pixtorm-engine
cargo test

# Python syntax sanity (use any env with the deps installed)
python3 -m py_compile engine/py/*.py engine/py/vendor/solstice_nodes/pixelart/*.py
python -m unittest discover -s engine/py -p 'test_*.py'
```

No linter/formatter is configured in `package.json`; keep the existing code style (2-space TS/Svelte, `rustfmt` defaults for Rust, 4-space Python).

## Non-Negotiable Constraints

- **Brand**: product name is **Pixtorm**; engine label is **Pixtorm Engine**. Do not reintroduce `pixelcraft`, `pixel-engine`, `AutoRig`, or `pixxxx` branding in UI/docs/paths. (`pixelsprite-canvas-v3` and `solstice-62m-pixel-art` remain only as external model/repo identifiers.)
- **Storage path**: `~/.pixtorm/` (`PIXTORM_HOME` overrides in the engine). Keep the one-time migration from the legacy `~/.pixelcraft/` directory (`app/src-tauri/src/storage.rs`).
- **Env vars**: everything is prefixed `PIXTORM_` (`PIXTORM_HOME`, `PIXTORM_ENGINE_BIN`, `PIXTORM_SPRITE_PYTHON`, `PIXTORM_SOLSTICE_PYTHON`, `PIXTORM_PLANNER_PYTHON`, `PIXTORM_PLANNER_MODEL`, `PIXTORM_SPRITE_DEVICE`, `PIXTORM_SOLSTICE_DEVICE`, `PIXTORM_SOLSTICE_MODEL`, `PIXTORM_SOLSTICE_TEXT`, `PIXTORM_HF_ENDPOINT`, `PIXTORM_HF_ENDPOINTS`). Do not add `PIXELCRAFT_*` or hardcoded `/Users/...` paths.
- **No bundled weights or generated artifacts**: model weights download at runtime into `~/.pixtorm/models/`; never commit `target/`, `node_modules/`, `dist/`, `models/`, `outputs/`, `*.safetensors`, `*.gguf`, caches, or generated assets.
- **License boundaries**: repo code is MIT. Keep vendor `LICENSE`/`NOTICE` files intact (`engine/py/vendor/solstice_nodes/`, `engine/py/vendor/pixelsprite/`). Do not add CC BY-NC generated sprites or third-party sample assets to the repo. Do not change license claims in `THIRD_PARTY_NOTICES.md` without verifying upstream terms.
- **No legacy revival**: `rig.auto`, `action.plan`, `render`, `prompt.random`, the old Qwen **rig planner**, `spec.rs`, `rig.rs`, `img.rs`, `.venv-llm`, experiments, scripts, notes, and sample assets are removed. Do not add them back. Motion frames are Solstice-only: legacy `walk` / `hop` / `idle` / `static` plus fixed recipes `run` / `jump` / `hurt` / `emote` / `slash` / `cast` / `shoot` / `block` and `turnaround` / `expression` sheets (see `engine/py/motion_recipes.py`), plus the **local motion/pack planner** (`engine/py/planner_sidecar.py`, Qwen3 4B Instruct MLX 4-bit optional catalog model + deterministic rule fallback) for on-demand custom `pose_plan` renders and pack planning. Automatic character suggestion chips and the CopyAnim pilot were removed (unusable) and must not be reinstated. No VFX emitters. Local inference must stay offline; new model weights require explicit user download via Models and permissive licensing.
- **Do not commit unless asked**; if asked, inspect `git status`/`git diff` and stage only intended files. Never commit secrets, personal paths, or model files.

## Architecture Cheatsheet

```text
Svelte UI
  └─ EngineClient (src/lib/engine) / StorageClient (src/lib/storage)
       └─ Tauri invoke('engine_call' | 'save_export' | 'list_objects' | ...)
            ├─ StdioWorkerClient (src-tauri/src/engine/worker.rs)
            │    └─ pixtorm-engine (engine/src/main.rs) ──stdio JSON-RPC──> Python sidecars
            ├─ storage.rs  ~/.pixtorm/assets/objects + models + cache
            └─ models.rs   catalog / download / activate / delete
```

Key files:

| Area | File |
|---|---|
| App shell, persistent tabs, shortcuts | `app/src/App.svelte` |
| Create flow / state machine / preview / accept-reject | `app/src/lib/components/CreateView.svelte` |
| Packs flow (world → plan → batched generate → select → save) | `app/src/lib/components/PacksView.svelte` |
| Library + inline rename + packs filter/grouping + refine modal | `app/src/lib/components/LibraryView.svelte`, `AssetRefineModal.svelte`, `ObjectPreview.svelte` |
| Models UI | `app/src/lib/components/ModelsView.svelte` |
| Engine/storage clients | `app/src/lib/engine/*`, `app/src/lib/storage/*` |
| i18n (zh source + en record) | `app/src/lib/i18n.svelte.ts` |
| IPC commands | `app/src-tauri/src/commands.rs` |
| Stored object/action schema, save merge, migrations | `app/src-tauri/src/storage.rs` |
| Model catalog + dependencies + downloader invocation | `app/src-tauri/src/models.rs` |
| Worker lifecycle + result mapping | `app/src-tauri/src/engine/{protocol,worker}.rs` |
| Engine JSON-RPC server + routing | `engine/src/main.rs` |
| Persistent Python sidecar management | `engine/src/sidecars.rs` |
| Solstice static + motion + batched pack generation | `engine/py/solstice_sidecar.py` |
| Local character motion + pack planner + rules fallback | `engine/py/planner_sidecar.py` |
| Pack taxonomy/category mapping + batching helpers | `engine/py/pack_common.py` |
| Motion recipe registry + pixel/pose/equip helpers | `engine/py/motion_recipes.py`, `engine/py/recipe_ops.py` |
| Local in-between frames (deterministic + optional neural) | `engine/py/inbetween.py`, `engine/py/train_inbetween.py` |
| Optional static Sprite Canvas v3 | `engine/py/sprite_sidecar.py` |
| Downloader | `engine/py/model_manager.py` |

## Frontend Rules

- Svelte 5 runes (`$state`, `$derived`, `$effect`, `$props`); no stores. All views in `App.svelte` stay mounted inside `<div class="view" hidden={...}>` — never switch back to `{#if}` unmounting (Create state and background jobs must survive tab switches). CreateView has a top `Sprite | Packs` segmented switch; both panes stay mounted with `hidden`, state survives switching, and Sprite/Packs keyboard/playback/plan effects must guard their own `active` (`spriteActive = active && mode === 'sprite'`, Packs `active={active && mode === 'packs'}`). Library-attached objects force Sprite mode.
- Packs are static-only: `pack.plan` → 12–16 assets on the fixed taxonomy (map to existing `category` via `pack_common.pack_category`), `pack.generate` → 4 candidates per asset in bounded Solstice GPU batches (real batched forward, not serial calls; failed batches split/retry; per-asset `asset_id`/`status` in `job.progress`). Keep 12–16 clamp, ASCII cleanup, id dedupe, view suffix normalization, and rules fallback; never add motion generation inside Packs. Saved packs use one `assets/packs/<pack_id>/pack.json` + normal object folders with `packId`/`packName`/`packType`; Library filters All/Packs/Singles, groups pack assets by `packType`, keeps rename/preview/delete/generate-motion working, and `AssetRefineModal` refines a single asset via `update_object_source` (keeps id/name/pack membership).
- Keyboard handlers inside `CreateView` must check `active` so hidden tabs do not fire `⌘/Ctrl+Enter`; animation playback effect also checks `active`.
- `currentStep`, `step1Locked`, `step2Locked` are derived in `CreateView.svelte`. Preserve these behaviors:
  - Step 2/3 can re-select candidates; Step 1 stays editable/regeneratable while no candidate is selected and no result exists.
  - Clicking the selected candidate deselects it (and clears attached Library state/candidates).
  - Result state shows only preview + Accept/Reject; Accept saves all artifacts and clears result; Reject clears result to options.
  - No separate Step 4 / preview-export step; export options are not in Create.
- Library continuation: `App.generateMotionFor(object)` sets `attachRequest`; `CreateView` loads one selected candidate from `object.thumbSrc` and passes `spritePath = <object.dir>/source.png`; Accept sends `objectId: attached.id` so `storage.rs` merges into the same object. Keep `ObjectRecord.category`/`view` populated and keep heuristic fallbacks for older `object.json` files.
- `i18n`: `zh` defines `MessageKey`; every key must exist in both `zh` and `en`. English is the international default (non-zh locales resolve to `en`). If you change backend error text, update `errorText()` regexes in `i18n.svelte.ts`. Use “motion” wording in English UI (not “animation”); Chinese UI uses “动作”.
- Random prompt button uses `app/src/lib/promptPresets.ts` (50 entries: 20 character / 15 item / 15 scene, filtered by current object type). Keep the count at 50 unless the product requirement changes. Packs' "Describe the world" dice uses `WORLD_PRESETS` in the same file (20 distinct world presets); keep 20 and avoid immediate repeats.
- Keep tab switching focus logic: `go('create')` increments `focusTick`; `focusActionable()` focuses prompt / first candidate / generate motion / accept depending on state.

## Backend Rules (Tauri / Rust)

- Storage writes are path-validated under `~/.pixtorm/`. Never join untrusted ids directly into paths; use existing `validate_component` / directory scans.
- `save_export` resolution order: matching `object_id` first, then `sprite_id` / legacy adoption / new object. Action id is `action_key` (`walk`/`hop`/`idle`/`static`/`run`/`jump`/`hurt`/`emote`/`slash`/`cast`/`shoot`/`block`/`turnaround`/`expression`; `custom` plans use `action_key: "custom"` and become `custom-<slug>-<hash>` folders from the action label), so regenerating an action overwrites that action’s files. Any new stored fields on `ObjectMeta`/`ObjectAction`/`SaveExportPayload`/`SavePackPayload`/`UpdateObjectSourcePayload` must use `#[serde(default)]` for backward compatibility with existing `object.json`. Pack storage: `save_pack` (validate all assets + fixed `packType` taxonomy, write `assets/packs/<pack_id>/pack.json` and object dirs with `packId`/`packName`/`packType`, empty actions), `list_packs` (counts objects by packId), `update_object_source` (path-validated `source.png`/prompt/view/spriteId replacement keeping id/name/pack fields, touches pack updated_at). Never join untrusted ids into paths; use `validate_component`/scans.
- Rename only changes `object.json.name`; never rename directories or ids. Keep `THIRD_PARTY_NOTICES`/docs claims accurate if catalog changes.
- Model catalog is `models.rs::catalog()`. Solstice patterns download only teacher/student + LICENSE/README (repo is ~19GB); never download the full repo by default. Dependencies: `solstice-prism-60m` for Solstice, `minilm-l12-v2` for Sprite Canvas v3. Categories are `sprite` and `planner` (single optional Qwen3 4B Instruct 2507 MLX 4-bit, Apache-2.0, ~2.3 GB, selective patterns, rule fallback when absent). Keep deletion dependency cleanup and `active.json` promotion behavior.
- Python interpreter discovery (`models.rs::find_python` and `sidecars.rs::python_for`): `PIXTORM_<KIND>_PYTHON` → preferred local `.venv-sprite` → `$HOME/ComfyUI/.venv/bin/python` → `python3`. Do not hardcode user paths.
- Tauri events: `engine://event` (`EngineEvent` for job.progress/done/error) and `model://progress` (`{category,id,percent}`). `StdioWorkerClient` retries once after restarting the worker on `method not found:` (stale binary). Rebuild `engine` release binary after protocol changes.
- `engine/src/main.rs` must stay in sync with `app/src-tauri/src/engine/protocol.rs`, `worker.rs` mappings, and `app/src/lib/engine/types.ts`/`tauriEngine.ts`. Method set is only `engine.status`, `sprite.generate`, `motion.plan`, `pack.plan`, `pack.generate`, `solstice.animate`, `solstice.turnaround`, `solstice.expression`, `job.cancel`. Progress `job.progress` carries optional `asset_id`/`status` for pack batches (`EngineEvent` fields are optional/serde default).
- Character Motion UI: Step 03 shows a free-form custom motion input (planned on demand via `engine.planMotion` when submitted) + a separate Basic actions row (`walk`/`hop`/`idle`/`hurt`/`turnaround`/`expression`). Automatic `Suggested motions` chips and the `CopyAnim` pilot were removed from the UI/engine because they were unusable — do not reintroduce them. Custom actions render with `motion: 'custom'` + `options.plan` (`pose_plan`) and optional `options.inbetween` (`auto|off|deterministic|neural`, default `auto`); planned actions save as Library custom actions using the plan label (`worker.rs::map_animate` → `actionKey: "custom"`, `custom: true`). Keep the planner's no-invented-equipment invariant: profile gear comes from the prompt/instruction, never from the LLM's own gear claim.
- Packaging: `app/src-tauri/tauri.conf.json` bundles `../../engine/py`, the release `pixtorm-engine`, and `requirements.txt` under `engine/`. Keep `worker.rs`/`sidecars.rs`/`models.rs` resource resolution working in both repo-checkout and packaged layouts (`PIXTORM_ENGINE_ROOT` is set by the worker). `.github/workflows/release.yml` builds ad-hoc signed, not-notarized macOS draft releases on `v*` tags with a mandatory `codesign --verify --deep --strict` + resource check; never bundle model weights.
- Error strings should be English by default (localized to Chinese through `errorText`/`stageLabel` in the frontend).

## Engine / Python Rules

- Sidecars use line-delimited JSON-RPC via `engine/py/sidecar_common.py::serve`; **never print to stdout** in sidecars (stdout is the protocol; `print` is redirected to stderr inside `serve`, but import-time output still breaks framing).
- Progress: `emit({"stage": "...", "percent": 0..100, "message": "..."})` → `{"notify": ...}`; `engine/src/main.rs` converts to `job.progress`. Use English stage/message text by default; frontend localizes known stages.
- Solstice sidecar renders all motion frames (`walk`/`hop`/`idle`/`static` + fixed recipes in `motion_recipes.py` + `custom` plans; `turnaround`/`expression` sheets) and handles `pack.generate` by batching multiple assets/candidates into bounded Solstice forwards (`pack_common.batch_assets`, `encode_many`, per-row conditioning + seeded noise, recursive `split_batch` on failure). The planner sidecar (`planner_sidecar.py`) is the only semantic planner: Qwen3 4B Instruct 2507 MLX 4-bit (`mlx-community/Qwen3-4B-Instruct-2507-4bit`, Apache-2.0) via `mlx_lm` for both `motion.plan` and `pack.plan`, with deterministic `rules_plan()` / `rules_pack_plan()` fallbacks; motion prompts/validation target 3–4 key poses and 2–12 frame sequences (built-in rule actions are 3–4 poses). Pack prompts target 12–16 assets on the fixed 15-type taxonomy, ASCII English visual prompts with view suffix, category mapping, id dedupe, clamp/fill. All runtime inference is offline-only; no cloud APIs or non-permissive weights. Redraw (`method=redraw`) uses 12 candidates + RePaint and is slow (~90s on M1 Pro); keep the per-step `progress` callback wired to `equip.inpaint`.
- Model routing: active sprite model `solstice-62m-pixel-art` (or no active + Solstice installed) → Solstice sidecar; otherwise Sprite Canvas v3 sidecar. `solstice.animate` always needs Solstice + Prism; `motion.plan`/`pack.plan` need the optional planner model for LLM plans and otherwise return rule-based plans; `pack.generate` routes like `sprite.generate` (Solstice batched; Sprite Canvas v3 sequential per asset in one call).
- Keep the vendored `walk.py::rescale` hop-clamp fix and local `walk(..., progress=None)` callback; upstream at the synced `v0.4.0-48-g7a409b6` commit lacks both. Do not edit vendored code casually; if a bug fix is required, document it in `ARCHITECTURE.md`/`RESEARCH.md` and keep vendor licenses (`LICENSE`/`NOTICE`).
- `sprite_path` support is required for Library continuation; do not remove it or rely on cache sprite cleanup.

## Common Task Recipes

- **Tune character-derived motion**: edit `engine/py/planner_sidecar.py` (`SYSTEM_PROMPT`, normalization/gear rules, or `rules_plan`), then run `test_planner.py`; the renderer is `motion_recipes.py::custom` + `recipe_ops.pose_keyframes`. Keep planner output validated/clamped and never let presets invent equipment.
- **In-between frames**: `engine/py/inbetween.py` inserts 1–2 frames between consecutive different keyframes within a 12-frame budget for `custom` (preserve one-shot base start/end and loop seam; `frame_ms` stays fixed so duration grows). Deterministic fallback = bbox morph + palette lock + align; optional neural model (<=2M params, 32x32) loads only from `~/.pixtorm/models/inbetween/inbetween-32/model.pt` or `PIXTORM_INBETWEEN_MODEL` (never bundled, not in Models catalog). `auto` respects `meta.json` `default_enabled` and skips transitions whose opaque-union change exceeds `AUTO_MAX_CHANGE=0.35` (avoid ghosting on large pose changes); `inbetween=off` disables. Always finish with palette lock + `align_to_base` safety net; keep `inbetween` metadata (`method`, `model`, `inserted`, `transitions`, optional `skipped_transitions`) wired through worker/TS. Train/evaluate locally with `engine/py/train_inbetween.py` (local sprites/render triplets only; save contact sheets to temp and report metrics honestly).
- **Add a legacy motion recipe/option**: add/update a `MotionRecipe` + handler in `engine/py/motion_recipes.py` (use `recipe_ops.py` helpers), update `CreateView.svelte` UI/state (+ i18n), `AnimateRequest` + `TauriEngineClient.animate` params, `engine/src/main.rs` forwarding, `worker.rs::map_animate` if result shape changes. Rebuild engine release binary. Note: character UI now uses custom motion input + the fixed basic action chips, not new fixed recipes.
- **Add a model**: add `CatalogModel` (+ optional dependency/patterns) in `models.rs`, description in `ModelsView.svelte`/`i18n.svelte.ts`, category loops in `models.rs`, routing/sidecar in `engine/src/main.rs` and `sidecars.rs` if it needs a new kind, and license notes in `THIRD_PARTY_NOTICES.md`.
- **Add a stored field**: `storage.rs` structs (serde default) → TS types (`app/src/lib/types.ts`, `storage/types.ts`) → `TauriStorage`/`BrowserStorage` mapping → UI if needed. Update `storage.rs` tests.
- **Tune Packs**: planner prompt/validation/rules in `engine/py/planner_sidecar.py` (`PACK_SYSTEM_PROMPT`, `normalize_pack_plan`, `rules_pack_plan`), taxonomy/category/view/batching in `engine/py/pack_common.py`; batch renderer in `solstice_sidecar.py::handle_pack_generate`; run `test_pack.py`. UI is `PacksView.svelte` (Create mode switch), `LibraryView.svelte` packs tab + `AssetRefineModal.svelte`; storage `save_pack`/`list_packs`/`update_object_source`. Packs are static-only.
- **Add a UI string**: add to both `zh` and `en` in `i18n.svelte.ts` (zh key order is the source of `MessageKey`), use `t('...')`.
- **Update docs**: English default (`README.md`, `ARCHITECTURE.md`, `AGENTS.md`, `RESEARCH.md`, `app/README.md`, `engine/README.md`). If updating user-facing Chinese docs, update `README.zh-CN.md`/`app/README.zh-CN.md` too. Do not reintroduce removed research artifacts.

## Verification Checklist

Before finishing a change:

1. Run the affected checks:
   - Frontend: `cd app && pnpm check && pnpm build`
   - Tauri Rust: `cd app/src-tauri && cargo test`
   - Engine Rust: `cd engine && cargo build --release && cargo test`
   - Python touched: `python3 -m py_compile engine/py/*.py engine/py/vendor/solstice_nodes/pixelart/*.py`, and `python -m unittest discover -s engine/py -p 'test_*.py'` (currently 47 tests incl. `test_pack.py`)
2. If protocol/engine changed, rebuild `engine/target/release/pixtorm-engine` and check real-model behavior when possible:
   `cd app/src-tauri && cargo test --lib engine::worker::tests::real_solstice_end_to_end -- --ignored`
3. Check `git status` for unintended files (no `target/`, `node_modules/`, `dist/`, model weights, caches, personal paths, secrets).
4. Update docs if behavior/UI/architecture changed.

## When Unsure

- Ask before destructive changes to user data (`~/.pixtorm/`, existing library objects) or before adding new model weights/dependencies.
- Prefer existing patterns and components; this project intentionally favors a small, local-only stack.
