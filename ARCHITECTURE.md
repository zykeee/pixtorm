# Pixtorm Architecture

**Local-first pixel art studio. Fully offline.**

This document describes how the current Pixtorm codebase is organized and how data flows through it. Research and model-selection rationale live in [`RESEARCH.md`](./RESEARCH.md); repository conventions for contributors and coding agents live in [`AGENTS.md`](./AGENTS.md).

## 1. System Overview

Pixtorm is a desktop-only application split across four layers:

```text
┌──────────────────────────────────────────────────────────────┐
│ Frontend (app/src, Svelte 5 + TypeScript)                    │
│  CreateView · LibraryView/ObjectPreview · ModelsView         │
│  EngineClient / StorageClient abstractions                   │
└───────────────────────┬──────────────────────────────────────┘
                        │ Tauri invoke / events
┌───────────────────────▼──────────────────────────────────────┐
│ Tauri backend (app/src-tauri/src, Rust)                      │
│  commands.rs   IPC commands + engine/model event forwarding  │
│  storage.rs    ~/.pixtorm assets, objects, actions, export   │
│  models.rs     model catalog, download, activate, delete     │
│  engine/       worker lifecycle + result mapping             │
└──────────┬───────────────────────────┬───────────────────────┘
           │ stdio JSON-RPC 2.0         │ spawns python
┌──────────▼──────────────┐   ┌────────▼───────────────────────┐
│ pixtorm-engine (Rust)   │   │ engine/py/model_manager.py     │
│ engine/src/main.rs      │   │  Hugging Face / mirror download│
│ sidecars.rs             │   └────────────────────────────────┘
└──────────┬──────────────┘
           │ line-delimited JSON-RPC over stdio (persistent child)
┌──────────▼───────────────────────────────────────────────────┐
│ Python sidecars (engine/py)                                  │
│  solstice_sidecar.py   static + walk/hop/idle/static motion  │
│  sprite_sidecar.py     optional Sprite Canvas v3 static      │
│  sidecar_common.py     request/notify loop                    │
│  vendor/{solstice_nodes,pixelsprite}                          │
└──────────────────────────────────────────────────────────────┘
```

Key principles:

- **Local-first / offline**: inference runs on the user's machine; no network is used except explicit model downloads and optional Hugging Face cache lookup.
- **Model weights are never bundled**: code is MIT; weights download on demand into `~/.pixtorm/models/` under their own licenses.
- **Native 32×32 pipeline**: Solstice generates 32×32 RGBA sprites and 32×32 motion frames; preview/export artifacts are upscaled 192px strips (4px gap) and 192px GIFs.
- **One active static model per category** stored in `~/.pixtorm/models/active.json`.
- **Motion always uses Solstice 62M + Prism 60M**; the active static model can be Solstice 62M or Sprite Canvas v3.

## 2. Repository Layout

```text
.
├── app/                         Desktop application
│   ├── src/                     Svelte 5 + TypeScript frontend
│   │   ├── App.svelte           Sidebar, persistent tabs, shortcuts, engine status
│   │   ├── app.css              Shared tokens and styles
│   │   └── lib/
│   │       ├── components/      CreateView, LibraryView, ObjectPreview, ModelsView
│   │       ├── engine/          EngineClient abstraction + Tauri implementation
│   │       ├── storage/         StorageClient abstraction + Tauri/browser implementations
│   │       ├── i18n.svelte.ts   zh/en strings, error localization, stage labels
│   │       ├── promptPresets.ts 50 built-in random prompt presets
│   │       ├── models.ts        Tauri model commands
│   │       ├── types.ts         Shared frontend types
│   │       └── demoData.ts      Frame strip geometry (192px, 4px gap)
│   ├── src-tauri/               Tauri 2 backend (commands, storage, models, worker)
│   │   ├── src/commands.rs      IPC handlers
│   │   ├── src/storage.rs       Object/action persistence, migrations, rename/delete
│   │   ├── src/models.rs        Model catalog, dependency lifecycle, downloads
│   │   ├── src/engine/          StdioWorkerClient + protocol types + result mapping
│   │   ├── icons/               App icon assets (icns/ico/png/svg)
│   │   └── tauri.conf.json
│   ├── README.md                App guide and UI behavior
│   └── package.json
├── engine/                      Rust worker + Python sidecars
│   ├── src/main.rs              JSON-RPC stdio server, model routing, progress events
│   ├── src/sidecars.rs          Persistent Python sidecar process management
│   ├── py/solstice_sidecar.py   Solstice 62M + Prism + Pixel Art Nodes
│   ├── py/sprite_sidecar.py     Sprite Canvas v3 + MiniLM
│   ├── py/model_manager.py      Downloader invoked by Rust models.rs
│   ├── py/sidecar_common.py     Line-delimited JSON-RPC loop + notify()
│   ├── py/vendor/               Vendored Apache-2.0 code (licenses retained)
│   └── README.md                Engine protocol and sidecar details
├── README.md                    Project overview, quickstart, license
├── ARCHITECTURE.md              This document
├── AGENTS.md                    Contributor/agent playbook
├── RESEARCH.md                  Model evaluation and deprecated-approach conclusions
├── THIRD_PARTY_NOTICES.md       Third-party code/model license inventory
├── LICENSE                      MIT
└── .gitignore
```

Removed on purpose: research experiments, scripts, outputs, historical notes, reference model repos/weights, legacy Rig/Planner code and the old `Pixel Art Nodes`-unrelated prototypes. Do not reintroduce them into the main tree.

## 3. Frontend Architecture

### 3.1 App shell (`app/src/App.svelte`)

- Owns the active view (`create` | `library` | `models`), locale, engine status, and Library refresh tick.
- **All three views stay mounted** inside `<div class="view" hidden={view !== ...}>`. Switching tabs does not destroy Create state or running UI state.
- `go(view)` increments `createFocusTick` when entering Create so CreateView focuses the current actionable control. `generateMotionFor(object)` sets `attachRequest` and navigates to Create.
- `⌘/Ctrl + 1/2/3` switches tabs; `nav` clicks call the same `go()`.
- Engine status is fetched once on mount via `engine.status()`; the sidebar shows `Pixtorm Engine` with a connected dot. Missing/offline status falls back to `UnavailableEngine` on the web.

### 3.2 CreateView (`lib/components/CreateView.svelte`)

State machine derived from user state:

```text
currentStep = selected ? 3 : (candidates.length > 0 || generating) ? 2 : 1
step1Locked = !!selected || generating || acting || !!result
step2Locked = !!result || acting
```

- **Step 01 Describe** (`!step1Locked`): object type (character/item/scene), view (front/side/back), prompt textarea, dice button sampling `PROMPT_PRESETS` for the current object type (50 total: 20 character/15 item/15 scene), Generate button + `⌘/Ctrl+Enter`.
- **Step 02 Choose sprite**: 8 skeleton placeholders while `generating`; candidate grid when done. Candidates stay selectable while in Motion as long as no result exists or job is running. Clicking the selected candidate toggles deselection, clears `attached`, and (for Library-attached objects) clears candidates to return to Step 01.
- **Step 03 Motion**: motion options depend on object type and prompt keywords:
  - character: `walk`, `hop`, `idle`
  - item: `idle`, `static`
  - scene: `static`, plus `idle` only if prompt matches flame/liquid/sway/float keywords
- Advanced options map to `AnimateRequest.options`: frames, facing, method (`shear`/`redraw`), kind (`auto`/`biped`/`quadruped`), idle mode override.
- **Result state** (`result !== null`): Step 03 shows inline preview (canvas, prev/next, play/pause, onion skin) and only Accept/Reject actions:
  - Reject clears the result and returns to motion options.
  - Accept calls `storage.saveToLibrary()` with all artifacts, clears result, shows “Added to Library”, and refreshes Library.
- **Existing Library object flow**: `attachRequest = { object, nonce }` loads category/view/prompt inferred from `object.json`, sets a single candidate with the object thumbnail, marks it selected, and passes `spritePath = <object.dir>/source.png` on animation. Accept sends `objectId = attached.id` so Rust merges the action into the same object. Re-select/deselect remains available before accepting.
- **Keyboard**: `⌘/Ctrl+Enter` triggers Generate in Steps 1/2 or Generate motion in Step 3 with no result; handler exits when `active === false`.
- **Preview rendering**: `canvasEl` draws the selected frame from `stripImg`; onion skin overlays the previous frame at 28% alpha. Playback effect pauses while `active === false`.
- `acceptedNote`/accepted state resets on new prompt/selection/motion/generation.

### 3.3 LibraryView & ObjectPreview

- Loads `ObjectRecord[]` via `storage.listObjects()` whenever `refreshKey` changes (App increments it after Accept).
- Object row: thumbnail, inline editable display name (pencil button beside the name), prompt, action chips, `＋ Generate motion` dashed chip (Tauri only), metadata, and header actions (Preview, Open folder, Clear).
- Rename calls `storage.renameObject(id, name)`; only `object.json.name` changes, id/directory remain stable.
- Clear/Delete flows use confirmation dialogs; preview modal can delete a single action.
- ObjectPreview loads `preview.gif` or `strip.png` through `read_object_asset` and plays frames; supports opening action/object folders.

### 3.4 ModelsView

- Displays categories from `listModels()`; currently only `sprite`.
- Model details popover shows repo, license, dependency note.
- Download/Activate/Delete call `models.ts` Tauri commands. Progress events arrive on `model://progress` with `{ category, id, percent }`.
- Deleting the active model promotes another installed model in the same category; deleting the last model using a dependency cleans up the dependency directory.

### 3.5 Engine and storage abstractions

- `lib/engine/types.ts`: `EngineClient` (`status`, `generateSprites`, `animate`, `cancel`) and request/result types.
- `lib/engine/tauriEngine.ts`: Tauri implementation; invokes `engine_call` per method, listens to `engine://event` filtered by job id, maps results into `Candidate[]`/`RenderResult`. Browser uses `unavailable.ts`.
- `lib/storage/types.ts`: `StorageClient`; `tauriStorage.ts` invokes Tauri commands and maps Rust rows; `browserStorage.ts` is a localStorage/download fallback for `pnpm dev` (no engine).
- `lib/i18n.svelte.ts`: `zh` defines the `MessageKey` union; `en` must implement every key. Error strings are localized with `errorText()` regexes; adding/changing backend error text requires updating translations.

## 4. Tauri Backend (Rust)

### 4.1 Commands (`app/src-tauri/src/commands.rs`)

| Command | Purpose |
|---|---|
| `storage_paths` | Return root/assets/objects/models/cache paths |
| `list_objects` | Read all object dirs + `object.json` + thumbnails |
| `rename_object` | Update display `name` only |
| `delete_object` / `delete_action` | Remove object or one action directory/files, return refreshed rows |
| `save_export` | Persist source + action artifacts and update `object.json` |
| `reveal_path` | Open a validated path under `~/.pixtorm` in Finder |
| `read_object_asset` | Read validated files under `assets/objects` as data URLs |
| `list_models` / `download_model` / `activate_model` / `delete_model` | Model lifecycle |
| `set_window_title` | Set main window title |
| `engine_status` / `engine_call` / `engine_cancel` | Bridge to `EngineClient` |

`engine_call` runs on `tauri::async_runtime::spawn_blocking`; `EngineEvent`s are emitted to the webview as `engine://event`. `download_model` similarly emits `model://progress`.

### 4.2 Storage (`app/src-tauri/src/storage.rs`)

Root: `~/.pixtorm/` (`PIXTORM_HOME` is honored by the engine worker, not used by Tauri storage init which resolves `$HOME`/`$USERPROFILE`). On init:

1. If `~/.pixtorm` does not exist and `~/.pixelcraft` exists, rename it (fallback recursive copy) to migrate legacy users.
2. Creates `models/`, `cache/`, `assets/objects/`.
3. Runs legacy migrations: `assets/characters` → `assets/objects`, and legacy `projects/`+`library.json` → object folders.

Directory layout:

```text
~/.pixtorm/
├── assets/objects/<object_id>/
│   ├── source.png
│   ├── object.json
│   └── actions/<action_id>/
│       ├── strip.png
│       ├── sheet.json
│       └── preview.gif
├── cache/
│   ├── sprites/          # candidates + metadata json
│   └── render/<job_id>/
└── models/
    ├── active.json
    ├── sprite/<model-id>/
    └── text/<dependency-id>/
```

`object.json` (`ObjectMeta`): `id`, `name`, `prompt`, `spriteId`, `category`, `view`, `createdAt`, `updatedAt`, `actions[]`. Each `ObjectAction`: `id`, `action`, `actionKey`, `custom`, `frames`, `durationMs`, `frameMs`, `createdAt`, `updatedAt`, `files[]`.

`save_export` resolution order:

1. If payload `object_id` matches an existing object (`id`, `name`, or directory name) → use it.
2. Otherwise resolve by `sprite_id`, then adopt legacy objects by matching prompt + source bytes; otherwise create a new object id `slug(prompt)-hash(sprite_id)`.
3. It writes `source.png`, fills empty `spriteId`/`category`/`view`, writes artifacts into `actions/<action_id>/`, rewrites `sheet.json` (`object`, `action_id`) and updates/creates the action entry with ordered files (`strip.png`, `sheet.json`, `preview.gif`).

This is how “Generate motion” on a Library object appends to the same object: the frontend sends `objectId: attached.id`.

### 4.3 Models (`app/src-tauri/src/models.rs`)

Catalog (`catalog()`):

- `solstice-62m-pixel-art` — Solstice 62M, repo `ThalisAI/solstice-62m-pixel-art`, Apache-2.0, selective `SOLSTICE_PATTERNS` (teacher/student 20-step + LICENSE/README), dependency `solstice-prism-60m` downloaded with `PRISM_PATTERNS`.
- `pixelsprite-canvas-v3` — Sprite Canvas v3, repo `ihor-umanets/pixelsprite-canvas-v3`, CC BY-NC 4.0, dependency MiniLM-L12-v2.

Data lives in `~/.pixtorm/models/{sprite,text}` with `active.json` storing `{ category: model_id }`. Downloads invoke `engine/py/model_manager.py` via a discovered Python interpreter (`PIXTORM_SPRITE_PYTHON` / `PIXTORM_SOLSTICE_PYTHON` → `.venv-sprite/bin/python` → `$HOME/ComfyUI/.venv/bin/python` → `python3`), parse progress lines, and import snapshots from the HF cache when already present. All model mutation is serialized with module-level mutexes.

### 4.4 Worker client (`app/src-tauri/src/engine/`)

- `protocol.rs`: `RpcRequest/Response`, `EngineEvent`, method constants (`engine.status`, `sprite.generate`, `solstice.animate`, `job.cancel`).
- `worker.rs` (`StdioWorkerClient`): locates `pixtorm-engine` (`PIXTORM_ENGINE_BIN` → packaged resources next to the app executable / macOS `Resources/engine/pixtorm-engine` → repo build `engine/target/release`, then debug), spawns it with piped stdio; a reader thread parses notifications/responses; `pending` maps request ids to channels, `events` maps job ids to event sinks. If the worker returns `method not found:`, it restarts the worker and retries once (supports stale long-running workers). `call()` maps raw results: `sprite.generate` → `Candidate[]`, `solstice.animate` → `RenderResult` (reads frame PNGs into data URLs, computes unique frame count, builds `plan`/`planBundle`/`qa`).

### 4.5 Packaged app resources and releases

`app/src-tauri/tauri.conf.json` bundles `engine/py`, `engine/target/release/pixtorm-engine`, and `engine/requirements.txt` into the app resources under `Resources/engine/` (macOS). At runtime:

- `worker.rs` resolves the bundled engine binary and sets `PIXTORM_ENGINE_ROOT` to its directory when a sibling `py/` exists.
- `engine/src/sidecars.rs` uses `PIXTORM_ENGINE_ROOT/py` for sidecar scripts when set; otherwise falls back to the repo checkout layout.
- `models.rs` resolves `model_manager.py` from the repo checkout first, then the bundled engine resources.
- Python interpreter discovery also checks `~/.pixtorm/.venv-sprite/bin/python` for packaged users.

Pushing a `v*` tag runs `.github/workflows/release.yml`: builds `pixtorm-engine`, builds the macOS Tauri app ad-hoc signed (`APPLE_SIGNING_IDENTITY=-`), verifies `codesign --verify --deep --strict` plus bundled engine/sidecar resources, packages `.dmg`/`.app.zip` + `SHA256SUMS.txt`, and creates a draft GitHub Release. The build is not notarized; model weights and any Python runtime are not bundled.

## 5. Engine Worker and Python Sidecars

### 5.1 `pixtorm-engine` (`engine/src/main.rs`)

Line-delimited JSON-RPC 2.0 on stdin/stdout. Requests: `{"id":N,"method":...,"params":{...}}`. Responses: `{"id":N,"result":...}` or `{"id":N,"error":{"code","message"}}`. Progress is sent as JSON-RPC notifications:

```json
{"jsonrpc":"2.0","method":"job.progress","params":{"event":"job.progress","job_id":"...","stage":"Generating motion","percent":42,"message":"..."}}
```

Protocol, status, progress, and error strings are English by default; the frontend localizes known stages/messages for the Chinese UI. Handled methods:

- `engine.status`: worker metadata (“Pixtorm Engine · Rust Worker”) and Solstice model availability.
- `sprite.generate`: requires `prompt`, optional `n` (1–16), `seed`, `category`, `view`, `job_id`. Writes candidates into `~/.pixtorm/cache/sprites/` (via `PIXTORM_HOME` or `~/.pixtorm`). Routes to:
  - `Kind::Solstice` when `active.json` sprite is `solstice-62m-pixel-art` or no active id is set and Solstice is installed.
  - `Kind::Sprite` otherwise (optional Sprite Canvas v3 + MiniLM).
- `solstice.animate`: requires an existing sprite (`sprite_path`, or `sprite_id` under `cache/sprites/`); requires Solstice + Prism; forwards motion/options/out_dir to the Solstice sidecar; returns its JSON result plus `sprite_path`. Output dir defaults to `~/.pixtorm/cache/render/<job_id>/` or provided `out_dir`.
- `job.cancel`: returns `{cancelled:false}` (synchronous sidecar calls are not interruptible).

`sidecars.rs` lazily spawns and keeps one persistent child per kind with `PYTHONUNBUFFERED=1`, offline HF/transformers env flags, and forwards sidecar notifications into `job.progress`. Python interpreter discovery: `PIXTORM_<KIND>_PYTHON` → `.venv-sprite/bin/python` → `$HOME/ComfyUI/.venv/bin/python` → `python3`.

### 5.2 Sidecar protocol (`engine/py/sidecar_common.py`)

Same line-delimited JSON-RPC shape as the worker. Sidecars receive `{"id","method","params"}`, emit progress with `emit({"stage":...,"percent":...,"message":...})` which becomes `{"notify":{...}}` on stdout, and return `{"id","result"}`. `serve()` redirects Python `print()` to stderr so model logs cannot corrupt the protocol stream.

### 5.3 Solstice sidecar (`engine/py/solstice_sidecar.py`)

- Imports vendored `pixelart` from `engine/py/vendor/solstice_nodes/` and runs on PyTorch/MPS when available (`PIXTORM_SOLSTICE_DEVICE` overrides).
- Resolves model/text dirs from params (`model_dir`, `text_dir`) or env/cache fallbacks (`PIXTORM_SOLSTICE_MODEL`, `PIXTORM_SOLSTICE_TEXT`).
- `sprite.generate`: loads student-20-step backend + Prism text encoder, samples `n` 32×32 RGBA candidates, writes `candidate.png` + metadata JSON to `out_dir`, emits progress stages.
- `solstice.animate`:
  - Reads source sprite, resizes to 32×32 if needed, emits loading 5%.
  - `motion=static` → one frame.
  - `walk`/`hop`: `sol_walk.walk(...)` with `frames` (4/6/8), `kind` (auto/biped/quadruped/hop), `method` (`shear` or `redraw`), `facing`; redraw uses 12 candidates + RePaint resampling and reports per-step progress 20→90%.
  - `idle`: `sol_idle.animate(...)` with `idle_mode` auto/body/float/flame/liquid/sway and frames 2–4.
  - Writes `frame_XX.png` (32px), `strip.png` (192px per frame, 4px gap, stride 196), `preview.gif` (192px, 120ms/frame), emits “saving motion” 92%, returns paths, counts, duration, timing.
- Vendored bug fix: `engine/py/vendor/solstice_nodes/pixelart/walk.py::rescale` clamps the vertical slice so hop stretching cannot create negative heights.

### 5.4 Sprite sidecar (`engine/py/sprite_sidecar.py`)

Optional static model adapter: loads vendored `pixelsprite` + MiniLM text encoder, returns 32×32 candidates via the same `sprite.generate` method. Requires `PIXTORM_SPRITE_MODEL_DIR` / `PIXTORM_SPRITE_TEXT_DIR` or local/HF-cache paths; device override `PIXTORM_SPRITE_DEVICE`.

### 5.5 Model downloader (`engine/py/model_manager.py`)

Invoked by Rust as a subprocess with repo/job arguments. Probes `huggingface.co` then `hf-mirror.com` (overrides `PIXTORM_HF_ENDPOINT` / `PIXTORM_HF_ENDPOINTS`), supports `allow_patterns` for selective downloads, prints JSON progress lines consumed by `models.rs`.

## 6. End-to-End Flows

### 6.1 Generate candidates and save a static sprite

1. CreateView validates `prompt`, sets `generating`, calls `engine.generateSprites({ prompt, n:8, category, view, jobId })`.
2. Tauri `engine_call('sprite.generate')` → Rust worker routes to Solstice or Sprite sidecar.
3. Sidecar writes candidates to `~/.pixtorm/cache/sprites/`, emits progress notifications; Tauri maps lines into `job.progress`; worker maps result paths to `data:` URLs.
4. User selects a candidate; Step 3 motion options appear.

### 6.2 Generate motion, preview, accept/reject

1. CreateView calls `engine.animate({ spriteId, spritePath?, prompt: captionText(), category, view, motion, options, jobId })`.
2. Worker calls `solstice.animate`; sidecar loads Solstice teacher + Prism, produces frames/strip/GIF in `~/.pixtorm/cache/render/<job_id>/`, emitting progress (leg redraw emits per-step).
3. Tauri maps result to `RenderResult`; CreateView enters result state, plays preview.
4. **Reject** clears `result`. **Accept** builds `LibraryRequest` (caption prompt, action, spriteId, `objectId: attached?.id ?? result.objectId`, category, view, frame stats, source/strip/gif data URLs, plan bundle, QA) and invokes `save_export`; CreateView clears result and shows “Added to Library”; App bumps `libraryTick`.

### 6.3 Continue motion for an existing Library object

1. Library row `＋ Generate motion` calls `onGenerateMotion(object)` → App sets `attachRequest` and navigates to Create.
2. CreateView loads prompt/category/view (from metadata or heuristics), creates one selected candidate from `object.thumbSrc`, and enables Step 3.
3. Animate passes `sprite_path = <object.dir>/source.png` and the existing sprite id; on Accept, `objectId = attached.id` is sent to `save_export`, which hits step 1 of its resolution order and appends/updates the action on the same object (stable action id `walk`/`hop`/`idle`/`static`; regenerating an existing action replaces its files).

### 6.4 Model download

1. ModelsView invokes `download_model(category, id)`.
2. Rust spawns `model_manager.py` with repo/patterns/dest; receives JSON progress lines and forwards `model://progress` events.
3. On success, Rust verifies required files, installs dependency (Prism for Solstice, MiniLM for Sprite Canvas v3), updates model list; `activate_model` writes `active.json`.

## 7. Storage Formats

- **Strip geometry**: 32×32 frames upscaled nearest-neighbor to 192×192 with 4px transparent gap (`FRAME_SIZE=192`, `FRAME_STRIDE=196`).
- **GIF**: 192×192 per frame, transparent, `duration=120ms`, loop forever.
- **sheet.json**: built by `buildSheetJson()` in frontend storage types; Rust injects `object` and `action_id` before writing. Contains format `pixtorm-sheet/v1`, prompt, action, frames, duration, QA, specs.
- **Candidate metadata**: sidecar writes a sibling `.json` for each sprite (`prompt`, `category`, `view`, `seed`, model info).
- **Image data transfer**: Rust worker/client converts local PNG/GIF paths to base64 `data:` URLs for the webview; requests back to Rust send base64 for `source_png_b64`, `strip_png_b64`, `gif_b64`.

## 8. Licensing Boundaries

- Repository code: MIT (`LICENSE`).
- Vendored code: `engine/py/vendor/solstice_nodes/` (ComfyUI Pixel Art Nodes, Apache-2.0 with LICENSE/NOTICE) and `engine/py/vendor/pixelsprite/` (Apache-2.0; LICENSE included).
- Runtime-downloaded weights keep their own terms: Solstice 62M Apache-2.0; Prism Gemma Terms; MiniLM Apache-2.0; Sprite Canvas v3 CC BY-NC 4.0 (non-commercial). See `THIRD_PARTY_NOTICES.md`.

## 9. Verification

```bash
# Frontend types + production build
cd app && pnpm check && pnpm build

# Tauri Rust tests (14 passed, 1 ignored by default)
cd app/src-tauri && cargo test

# Engine worker build / tests
cd engine && cargo build --release && cargo test

# Real model end-to-end (requires Solstice 62M + Prism in ~/.pixtorm/models)
cd app/src-tauri && cargo test --lib engine::worker::tests::real_solstice_end_to_end -- --ignored

# Python syntax sanity
python3 -m py_compile engine/py/*.py
```

## 10. Extension Points

- **Add a motion/option**: extend `MotionType`/options in `CreateView.svelte`, `AnimateRequest` in `app/src/lib/engine/types.ts`, params forwarding in `engine/src/main.rs` and `solstice_sidecar.py`, then mapping in `worker.rs::map_animate`.
- **Add a static model**: add a `CatalogModel` entry (+ optional dependency) in `app/src-tauri/src/models.rs`, add UI description in `ModelsView.svelte`/`i18n.svelte.ts`, and ensure routing/sidecar support in `engine/src/main.rs`.
- **Add an engine method**: add constant in `app/src-tauri/src/engine/protocol.rs`, handler in `engine/src/main.rs`, mapping in `worker.rs`, and frontend method in `lib/engine/*`. Rebuild `pixtorm-engine`.
- **Add a storage field**: update `ObjectMeta`/`ObjectAction`/`SaveExportPayload` in `storage.rs` with `#[serde(default)]` for backwards compatibility, then corresponding TypeScript types and UI.

Known limitations: only Solstice `walk/hop/idle/static`; no VFX/slash/cast/dodge/jump; Python runtime not bundled (expects local torch/transformers environment); no checksum verification for model downloads; macOS/MPS is the primary tested platform.
