# AGENTS.md

Guide for coding agents and contributors working on Pixtorm.

> Default language for code, comments, commit messages, docs, and protocol/status/error strings is **English**. Chinese is allowed only in localized UI copy (`app/src/lib/i18n.svelte.ts` `zh` dictionary) and Chinese documentation files (e.g. `README.zh-CN.md`). Do not add new Chinese defaults elsewhere.

## Read First

1. `ARCHITECTURE.md` — system layers, data flows, storage schema, engine protocol, extension points.
2. `RESEARCH.md` — why the current model stack (Solstice 62M + Prism + Pixel Art Nodes) was chosen and which approaches (Rig, Qwen planner, hybrid, in-between, etc.) were removed.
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
cargo test               # unit tests (currently 14 passed, 1 ignored)
cargo test --lib engine::worker::tests::real_solstice_end_to_end -- --ignored   # requires local models + release engine (~14s)

# Engine worker (from engine/)
cargo build --release    # produces engine/target/release/pixtorm-engine
cargo test

# Python syntax sanity (use any env with the deps installed)
python3 -m py_compile engine/py/*.py
```

No linter/formatter is configured in `package.json`; keep the existing code style (2-space TS/Svelte, `rustfmt` defaults for Rust, 4-space Python).

## Non-Negotiable Constraints

- **Brand**: product name is **Pixtorm**; engine label is **Pixtorm Engine**. Do not reintroduce `pixelcraft`, `pixel-engine`, `AutoRig`, or `pixxxx` branding in UI/docs/paths. (`pixelsprite-canvas-v3` and `solstice-62m-pixel-art` remain only as external model/repo identifiers.)
- **Storage path**: `~/.pixtorm/` (`PIXTORM_HOME` overrides in the engine). Keep the one-time migration from the legacy `~/.pixelcraft/` directory (`app/src-tauri/src/storage.rs`).
- **Env vars**: everything is prefixed `PIXTORM_` (`PIXTORM_HOME`, `PIXTORM_ENGINE_BIN`, `PIXTORM_SPRITE_PYTHON`, `PIXTORM_SOLSTICE_PYTHON`, `PIXTORM_SPRITE_DEVICE`, `PIXTORM_SOLSTICE_DEVICE`, `PIXTORM_SOLSTICE_MODEL`, `PIXTORM_SOLSTICE_TEXT`, `PIXTORM_HF_ENDPOINT`, `PIXTORM_HF_ENDPOINTS`). Do not add `PIXELCRAFT_*` or hardcoded `/Users/...` paths.
- **No bundled weights or generated artifacts**: model weights download at runtime into `~/.pixtorm/models/`; never commit `target/`, `node_modules/`, `dist/`, `models/`, `outputs/`, `*.safetensors`, `*.gguf`, caches, or generated assets.
- **License boundaries**: repo code is MIT. Keep vendor `LICENSE`/`NOTICE` files intact (`engine/py/vendor/solstice_nodes/`, `engine/py/vendor/pixelsprite/`). Do not add CC BY-NC generated sprites or third-party sample assets to the repo. Do not change license claims in `THIRD_PARTY_NOTICES.md` without verifying upstream terms.
- **No legacy revival**: `rig.auto`, `action.plan`, `render`, `prompt.random`, Qwen planner, `spec.rs`, `rig.rs`, `img.rs`, `planner_sidecar.py`, `.venv-llm`, experiments, scripts, notes, and sample assets are removed. Do not add them back. Motion is Solstice-only: `walk` / `hop` / `idle` / `static`, no VFX.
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
| Library + inline rename + generate motion entry | `app/src/lib/components/LibraryView.svelte`, `ObjectPreview.svelte` |
| Models UI | `app/src/lib/components/ModelsView.svelte` |
| Engine/storage clients | `app/src/lib/engine/*`, `app/src/lib/storage/*` |
| i18n (zh source + en record) | `app/src/lib/i18n.svelte.ts` |
| IPC commands | `app/src-tauri/src/commands.rs` |
| Stored object/action schema, save merge, migrations | `app/src-tauri/src/storage.rs` |
| Model catalog + dependencies + downloader invocation | `app/src-tauri/src/models.rs` |
| Worker lifecycle + result mapping | `app/src-tauri/src/engine/{protocol,worker}.rs` |
| Engine JSON-RPC server + routing | `engine/src/main.rs` |
| Persistent Python sidecar management | `engine/src/sidecars.rs` |
| Solstice static + motion | `engine/py/solstice_sidecar.py` |
| Optional static Sprite Canvas v3 | `engine/py/sprite_sidecar.py` |
| Downloader | `engine/py/model_manager.py` |

## Frontend Rules

- Svelte 5 runes (`$state`, `$derived`, `$effect`, `$props`); no stores. All views in `App.svelte` stay mounted inside `<div class="view" hidden={...}>` — never switch back to `{#if}` unmounting (Create state and background jobs must survive tab switches).
- Keyboard handlers inside `CreateView` must check `active` so hidden tabs do not fire `⌘/Ctrl+Enter`; animation playback effect also checks `active`.
- `currentStep`, `step1Locked`, `step2Locked` are derived in `CreateView.svelte`. Preserve these behaviors:
  - Step 2/3 can re-select candidates; Step 1 stays editable/regeneratable while no candidate is selected and no result exists.
  - Clicking the selected candidate deselects it (and clears attached Library state/candidates).
  - Result state shows only preview + Accept/Reject; Accept saves all artifacts and clears result; Reject clears result to options.
  - No separate Step 4 / preview-export step; export options are not in Create.
- Library continuation: `App.generateMotionFor(object)` sets `attachRequest`; `CreateView` loads one selected candidate from `object.thumbSrc` and passes `spritePath = <object.dir>/source.png`; Accept sends `objectId: attached.id` so `storage.rs` merges into the same object. Keep `ObjectRecord.category`/`view` populated and keep heuristic fallbacks for older `object.json` files.
- `i18n`: `zh` defines `MessageKey`; every key must exist in both `zh` and `en`. English is the international default (non-zh locales resolve to `en`). If you change backend error text, update `errorText()` regexes in `i18n.svelte.ts`. Use “motion” wording in English UI (not “animation”); Chinese UI uses “动作”.
- Random prompt button uses `app/src/lib/promptPresets.ts` (50 entries: 20 character / 15 item / 15 scene, filtered by current object type). Keep the count at 50 unless the product requirement changes.
- Keep tab switching focus logic: `go('create')` increments `focusTick`; `focusActionable()` focuses prompt / first candidate / generate motion / accept depending on state.

## Backend Rules (Tauri / Rust)

- Storage writes are path-validated under `~/.pixtorm/`. Never join untrusted ids directly into paths; use existing `validate_component` / directory scans.
- `save_export` resolution order: matching `object_id` first, then `sprite_id` / legacy adoption / new object. Action id is `action_key` (`walk`/`hop`/`idle`/`static`), so regenerating an action overwrites that action’s files. Any new stored fields on `ObjectMeta`/`ObjectAction`/`SaveExportPayload` must use `#[serde(default)]` for backward compatibility with existing `object.json`.
- Rename only changes `object.json.name`; never rename directories or ids. Keep `THIRD_PARTY_NOTICES`/docs claims accurate if catalog changes.
- Model catalog is `models.rs::catalog()`. Solstice patterns download only teacher/student + LICENSE/README (repo is ~19GB); never download the full repo by default. Dependencies: `solstice-prism-60m` for Solstice, `minilm-l12-v2` for Sprite Canvas v3. Keep deletion dependency cleanup and `active.json` promotion behavior.
- Python interpreter discovery (`models.rs::find_python` and `sidecars.rs::python_for`): `PIXTORM_<KIND>_PYTHON` → preferred local `.venv-sprite` → `$HOME/ComfyUI/.venv/bin/python` → `python3`. Do not hardcode user paths.
- Tauri events: `engine://event` (`EngineEvent` for job.progress/done/error) and `model://progress` (`{category,id,percent}`). `StdioWorkerClient` retries once after restarting the worker on `method not found:` (stale binary). Rebuild `engine` release binary after protocol changes.
- `engine/src/main.rs` must stay in sync with `app/src-tauri/src/engine/protocol.rs`, `worker.rs` mappings, and `app/src/lib/engine/types.ts`/`tauriEngine.ts`. Method set is only `engine.status`, `sprite.generate`, `solstice.animate`, `job.cancel`.
- Packaging: `app/src-tauri/tauri.conf.json` bundles `../../engine/py`, the release `pixtorm-engine`, and `requirements.txt` under `engine/`. Keep `worker.rs`/`sidecars.rs`/`models.rs` resource resolution working in both repo-checkout and packaged layouts (`PIXTORM_ENGINE_ROOT` is set by the worker). `.github/workflows/release.yml` builds ad-hoc signed, not-notarized macOS draft releases on `v*` tags with a mandatory `codesign --verify --deep --strict` + resource check; never bundle model weights.
- Error strings should be English by default (localized to Chinese through `errorText`/`stageLabel` in the frontend).

## Engine / Python Rules

- Sidecars use line-delimited JSON-RPC via `engine/py/sidecar_common.py::serve`; **never print to stdout** in sidecars (stdout is the protocol; `print` is redirected to stderr inside `serve`, but import-time output still breaks framing).
- Progress: `emit({"stage": "...", "percent": 0..100, "message": "..."})` → `{"notify": ...}`; `engine/src/main.rs` converts to `job.progress`. Use English stage/message text by default; frontend localizes known stages.
- Solstice sidecar is the only animation engine (`walk`/`hop`/`idle`/`static`). Redraw (`method=redraw`) uses 12 candidates + RePaint and is slow (~90s on M1 Pro); keep the per-step `progress` callback wired to `equip.inpaint`.
- Model routing: active sprite model `solstice-62m-pixel-art` (or no active + Solstice installed) → Solstice sidecar; otherwise Sprite Canvas v3 sidecar. `solstice.animate` always needs Solstice + Prism.
- Keep the vendored `walk.py::rescale` hop-clamp fix. Do not edit vendored code casually; if a bug fix is required, document it in `ARCHITECTURE.md`/`RESEARCH.md` and keep vendor licenses.
- `sprite_path` support is required for Library continuation; do not remove it or rely on cache sprite cleanup.

## Common Task Recipes

- **Add a motion option/parameter**: update `CreateView.svelte` UI/state, `AnimateRequest` + `TauriEngineClient.animate` params, `engine/src/main.rs` forwarding, `solstice_sidecar.py` handling, `worker.rs::map_animate` if result shape changes, and i18n keys in both languages. Rebuild engine release binary.
- **Add a static model**: add `CatalogModel` (+ optional dependency/patterns) in `models.rs`, description in `ModelsView.svelte`/`i18n.svelte.ts`, routing in `engine/src/main.rs` if it needs a new sidecar kind, and license notes in `THIRD_PARTY_NOTICES.md`.
- **Add a stored field**: `storage.rs` structs (serde default) → TS types (`app/src/lib/types.ts`, `storage/types.ts`) → `TauriStorage`/`BrowserStorage` mapping → UI if needed. Update `storage.rs` tests.
- **Add a UI string**: add to both `zh` and `en` in `i18n.svelte.ts` (zh key order is the source of `MessageKey`), use `t('...')`.
- **Update docs**: English default (`README.md`, `ARCHITECTURE.md`, `AGENTS.md`, `RESEARCH.md`, `app/README.md`, `engine/README.md`). If updating user-facing Chinese docs, update `README.zh-CN.md`/`app/README.zh-CN.md` too. Do not reintroduce removed research artifacts.

## Verification Checklist

Before finishing a change:

1. Run the affected checks:
   - Frontend: `cd app && pnpm check && pnpm build`
   - Tauri Rust: `cd app/src-tauri && cargo test`
   - Engine Rust: `cd engine && cargo build --release && cargo test`
   - Python touched: `python3 -m py_compile <files>`
2. If protocol/engine changed, rebuild `engine/target/release/pixtorm-engine` and check real-model behavior when possible:
   `cd app/src-tauri && cargo test --lib engine::worker::tests::real_solstice_end_to_end -- --ignored`
3. Check `git status` for unintended files (no `target/`, `node_modules/`, `dist/`, model weights, caches, personal paths, secrets).
4. Update docs if behavior/UI/architecture changed.

## When Unsure

- Ask before destructive changes to user data (`~/.pixtorm/`, existing library objects) or before adding new model weights/dependencies.
- Prefer existing patterns and components; this project intentionally favors a small, local-only stack.
