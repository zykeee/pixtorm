# Pixtorm Architecture

**Local-first pixel art studio. Fully offline.**

This document describes how the current Pixtorm codebase is organized and how data flows through it. Research and model-selection rationale live in [`RESEARCH.md`](./RESEARCH.md); repository conventions for contributors and coding agents live in [`AGENTS.md`](./AGENTS.md).

## 1. System Overview

Pixtorm is a desktop-only application split across four layers:

```text
┌──────────────────────────────────────────────────────────────┐
│ Frontend (app/src, Svelte 5 + TypeScript)                    │
│  CreateView (Sprite|Packs) · LibraryView/ObjectPreview       │
│  PacksView · AssetRefineModal · ModelsView                   │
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
│  solstice_sidecar.py   static+recipe motion+view/expr+pack     │
│  planner_sidecar.py    local motion + pack planner (MLX)      │
│  sprite_sidecar.py     optional Sprite Canvas v3 static       │
│  motion_recipes.py     data-driven motion recipe registry     │
│  recipe_ops.py         deterministic + equip edit helpers     │
│  pack_common.py        pack taxonomy + batching helpers       │
│  sidecar_common.py     request/notify loop                    │
│  vendor/{solstice_nodes,pixelsprite}                          │
└──────────────────────────────────────────────────────────────┘
```

Key principles:

- **Local-first / offline**: inference runs on the user's machine; no network is used except explicit model downloads and optional Hugging Face cache lookup.
- **Model weights are never bundled**: code is MIT; weights download on demand into `~/.pixtorm/models/` under their own licenses.
- **Native 32×32 pipeline**: Solstice generates 32×32 RGBA sprites and 32×32 motion frames; preview/export artifacts are upscaled 192px strips (4px gap) and 192px GIFs.
- **One active static model per category** stored in `~/.pixtorm/models/active.json`.
- **Motion always uses Solstice 62M + Prism 60M**; the active static model can be Solstice 62M or Sprite Canvas v3. Character motion suggestions are derived per character by a local planner sidecar (Qwen3 4B MLX 4-bit when installed, rule-based fallback otherwise); motion frames are drawn with reference-guided pose keyframes plus deterministic transforms, and planned/custom keyframe sequences insert 1–2 local in-between frames between different key poses (optional small locally trained model under `~/.pixtorm/models/inbetween/` + deterministic pixel fallback). Everything is local-only and offline; no cloud APIs and no new bundled weights or downloadable catalog entries beyond the optional planner model in the Models page.

## 2. Repository Layout

```text
.
├── app/                         Desktop application
│   ├── src/                     Svelte 5 + TypeScript frontend
│   │   ├── App.svelte           Sidebar, persistent tabs, shortcuts, engine status
│   │   ├── app.css              Shared tokens and styles
│   │   └── lib/
│   │       ├── components/      CreateView, PacksView, LibraryView, AssetRefineModal, ObjectPreview, ModelsView
│   │       ├── engine/          EngineClient abstraction + Tauri implementation
│   │       ├── storage/         StorageClient abstraction + Tauri/browser implementations
│   │       ├── i18n.svelte.ts   zh/en strings, error localization, stage labels
│   │       ├── promptPresets.ts 50 built-in random prompt presets
│   │       ├── models.ts        Tauri model commands
│   │       ├── types.ts         Shared frontend types
│   │       └── demoData.ts      Frame strip geometry (192px, 4px gap)
│   ├── src-tauri/               Tauri 2 backend (commands, storage, models, worker)
│   │   ├── src/commands.rs      IPC handlers
│   │   ├── src/storage.rs       Object/action/pack persistence, migrations, rename/delete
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
│   ├── py/planner_sidecar.py    Local motion + pack planner (Qwen3 MLX + rule fallback)
│   ├── py/pack_common.py        Pack taxonomy, category/view mapping, batching helpers
│   ├── py/motion_recipes.py     Motion recipe registry + local recipe handlers
│   ├── py/recipe_ops.py         Deterministic pixel ops + pose/equip helpers
│   ├── py/inbetween.py          Local in-between frame generation (deterministic + optional neural)
│   ├── py/train_inbetween.py    Local training/evaluation script for the optional in-between model
│   ├── py/test_recipes.py       Model-free unit tests for recipes and pixel ops
│   ├── py/test_planner.py       Model-free unit tests for the motion planner
│   ├── py/test_pack.py          Model-free tests for pack planning + batching helpers
│   ├── py/test_inbetween.py     Model-free tests for in-between expansion, fallback and safety net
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

A top segmented switch toggles `Sprite` (existing flow) / `Packs`; the two panes stay mounted with `hidden` so switching preserves state, and keyboard/playback/plan effects check `spriteActive = active && mode === 'sprite'`. Library-attached objects force Sprite mode. The Packs pane is `PacksView.svelte`:

```text
Packs: 01 world paragraph → pack.plan (12–16 assets, fixed taxonomy, LLM or rules)
    → 02 plan preview (name/description/source/asset rows) → Generate all
    → 03 pack.generate (4 candidates per asset, batched in Solstice)
    → grouped by packType, per-asset select/include/exclude/regenerate/retry
    → Accept selected → savePackage (one pack + object records) → success + Open Library
```

`PacksView` derives `currentStep` from state (`saved → success`, `assets/generating → 3`, `plan → 2`, else 1); `active={active && mode === 'packs'}` guards its `⌘/Ctrl+Enter` handler. Pack progress notifications update per-asset status via optional `asset_id`/`status`. `Discard all` clears plan/results without saving. Generation/regeneration uses one `pack.generate` call per action; candidate 0 is selected by default; prompts are editable and normalized with a `, {view} view` suffix before engine/save.

Sprite state machine derived from user state:

```text
currentStep = selected ? 3 : (candidates.length > 0 || generating) ? 2 : 1
step1Locked = !!selected || generating || acting || !!result
step2Locked = !!result || acting
```

- **Step 01 Describe** (`!step1Locked`): object type (character/item/scene), view (front/side/back), prompt textarea, dice button sampling `PROMPT_PRESETS` for the current object type (50 total: 20 character/15 item/15 scene), Generate button + `⌘/Ctrl+Enter`.
- **Step 02 Choose sprite**: 8 skeleton placeholders while `generating`; candidate grid when done. Candidates stay selectable while in Motion as long as no result exists or job is running. Clicking the selected candidate toggles deselection, clears `attached`, and (for Library-attached objects) clears candidates to return to Step 01.
- **Step 03 Motion**: motion options depend on object type, view and prompt keywords:
  - character: planner-derived suggestion chips (label, description, poses, sequence, frame rate, loop) from `motion.plan`; free-form custom motion input (`create custom`) that is planned on demand; base actions kept in a separate row: `walk`/`hop`/`idle`/`hurt` (all views), `turnaround` (all views), `expression` (front/side, not back). Legacy fixed character actions (`run`/`jump`/`emote`/`slash`/`cast`/`shoot`/`block`) remain in the engine for compatibility/storage but are no longer shown as a global menu.
  - item: `idle`, `static`
  - scene: `static`, plus `idle` only if prompt matches flame/liquid/sway/float keywords
- Character suggestions load automatically when a candidate is selected (or a Library object is attached) via `engine.planMotion({ prompt (no view suffix), category, view, jobId })`; a loading state shows skeletons while the local planner runs. Clicking a suggestion selects its plan; typing in the custom motion field deselects suggestions. Generating a suggestion or custom motion calls `engine.animate({ motion: 'custom', options: { paletteLock, plan } })`; custom text first calls `planMotion({ instruction })` and animates the returned action.
- Advanced options map to `AnimateRequest.options`: frames, facing, method (`shear`/`redraw`), kind (`auto`/`biped`/`quadruped`), idle mode override, palette lock (default on) and expression (hurt). Animate requests carry the selected candidate's `seed` so reference-guided poses match the sprite's noise path. `turnaround` calls `engine.turnaround()` and `expression` calls `engine.expression()`; both return the same `RenderResult` shape and can be accepted into Library. Planned/custom actions are saved with `actionKey: 'custom'`, `custom: true`, and the model-derived label as `action`; `storage.rs` derives a stable `custom-<slug>-<hash>` action folder from the label and shows the label in Library.
- **Result state** (`result !== null`): Step 03 shows inline preview (canvas, prev/next, play/pause, onion skin) and only Accept/Reject actions:
  - Reject clears the result and returns to motion options.
  - Accept calls `storage.saveToLibrary()` with all artifacts, clears result, shows “Added to Library”, and refreshes Library.
- **Existing Library object flow**: `attachRequest = { object, nonce }` loads category/view/prompt inferred from `object.json`, sets a single candidate with the object thumbnail, marks it selected, and passes `spritePath = <object.dir>/source.png` on animation. Accept sends `objectId = attached.id` so Rust merges the action into the same object. Re-select/deselect remains available before accepting.
- **Keyboard**: `⌘/Ctrl+Enter` triggers Generate in Steps 1/2 or Generate motion in Step 3 with no result; handler exits when `active === false`.
- **Preview rendering**: `canvasEl` draws the selected frame from `stripImg`; onion skin overlays the previous frame at 28% alpha. Playback effect pauses while `active === false`.
- `acceptedNote`/accepted state resets on new prompt/selection/motion/generation.

### 3.3 LibraryView & ObjectPreview

- Loads `ObjectRecord[]`, `PackRecord[]` (`listPacks`) whenever `refreshKey` changes (App increments it after Accept/Pack save).
- Filter tabs **All / Packs / Singles**. Pack cards show up to 5 cover thumbnails, name, description, world snippet, asset count, updated time, open-folder and expand/collapse. Expanded packs group assets by `packType` with localized headers and counts. Objects carrying `packId` belong to their pack; objects without stay in Singles.
- Both pack assets and singles share the asset card: thumbnail, inline editable display name (pencil button), prompt, action chips, `＋ Generate motion` dashed chip (Tauri only), metadata, and header actions (Preview, Open folder, Clear). Pack assets additionally show a `Regenerate` chip that opens `AssetRefineModal`.
- `AssetRefineModal` is an offline per-asset editor: edit prompt + view, call `engine.generateSprites` (4 candidates, active static model), pick a candidate, Apply (`storage.updateObjectSource` → `update_object_source`, replacing `source.png` + prompt/view/spriteId while preserving object id/name/pack fields) or Cancel. Local only; no animation.
- Rename calls `storage.renameObject(id, name)`; only `object.json.name` changes, id/directory remain stable. Clear/Delete flows use confirmation dialogs; preview modal can delete a single action. For static-only pack objects with no actions, `ObjectPreview` displays `source.png` and an open-object-folder button.
- ObjectPreview loads `preview.gif` or `strip.png` through `read_object_asset` and plays frames; supports opening action/object folders.

### 3.4 ModelsView

- Displays categories from `listModels()`; currently `sprite` (static models) and `planner` (Qwen3 4B Instruct MLX 4-bit, ~2.3 GB, Apache-2.0, with training/license description in i18n). Planner is a single-model category with the same download/activate/delete lifecycle; `ensure_models` imports already-downloaded HF cache snapshots for all catalog categories.
- Model details popover shows repo, license, dependency note.
- Download/Activate/Delete call `models.ts` Tauri commands. Progress events arrive on `model://progress` with `{ category, id, percent }`.
- Deleting the active model promotes another installed model in the same category; deleting the last model using a dependency cleans up the dependency directory.

### 3.5 Engine and storage abstractions

- `lib/engine/types.ts`: `EngineClient` (`status`, `generateSprites`, `planMotion`, `planPack`, `generatePack`, `animate`, `copyAnim`, `turnaround`, `expression`, `cancel`) and request/result types (`MotionType` covers legacy + new recipes + sheets + `custom`; `MotionProfile`/`MotionActionPlan`/`MotionPlanRequest`/`MotionPlanResponse` describe planned motion; `PackPlanRequest`/`PackPlanResponse`/`PackGenerateRequest`/`PackGenerateResponse` describe packs).
- `lib/engine/tauriEngine.ts`: Tauri implementation; invokes `engine_call` per method, listens to `engine://event` filtered by job id, maps results into `Candidate[]`/`RenderResult`/pack results. Browser uses `unavailable.ts`.
- `lib/storage/types.ts`: `StorageClient` (`savePack`, `listPacks`, `updateObjectSource` added); `tauriStorage.ts` invokes Tauri commands and maps Rust rows; `browserStorage.ts` is a localStorage/download fallback for `pnpm dev` (no engine), including pack metadata in `pixtorm.packs.v1`.
- `lib/i18n.svelte.ts`: `zh` defines the `MessageKey` union; `en` must implement every key. Error strings are localized with `errorText()` regexes; stage names with `stageLabel()`; pack taxonomy labels with `packTypeLabel()`.

## 4. Tauri Backend (Rust)

### 4.1 Commands (`app/src-tauri/src/commands.rs`)

| Command | Purpose |
|---|---|
| `storage_paths` | Return root/assets/objects/models/cache paths |
| `list_objects` | Read all object dirs + `object.json` + thumbnails |
| `rename_object` | Update display `name` only |
| `delete_object` / `delete_action` | Remove object or one action directory/files, return refreshed rows (pack assets touch pack `updated_at`) |
| `save_export` | Persist source + action artifacts and update `object.json` (preserves pack fields) |
| `save_pack` | Save accepted pack assets as object records + `assets/packs/<pack_id>/pack.json`; validates payload and ids |
| `list_packs` | Scan pack dirs + object pack fields, return pack rows with `objectCount` |
| `update_object_source` | Replace one object's `source.png` (+ optional prompt/view/spriteId) for pack refinement, preserving id/name/pack membership |
| `reveal_path` | Open a validated path under `~/.pixtorm` in Finder |
| `read_object_asset` | Read validated files under `assets/objects` as data URLs |
| `list_models` / `download_model` / `activate_model` / `delete_model` | Model lifecycle |
| `set_window_title` | Set main window title |
| `engine_status` / `engine_call` / `engine_cancel` | Bridge to `EngineClient` |

`engine_call` runs on `tauri::async_runtime::spawn_blocking`; `EngineEvent`s are emitted to the webview as `engine://event`. `download_model` similarly emits `model://progress`.

### 4.2 Storage (`app/src-tauri/src/storage.rs`)

Root: `~/.pixtorm/` (`PIXTORM_HOME` is honored by the engine worker, not used by Tauri storage init which resolves `$HOME`/`$USERPROFILE`). On init:

1. If `~/.pixtorm` does not exist and `~/.pixelcraft` exists, rename it (fallback recursive copy) to migrate legacy users.
2. Creates `models/`, `cache/`, `assets/objects/`, `assets/packs/`.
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
├── assets/packs/<pack_id>/
│   └── pack.json
├── cache/
│   ├── sprites/          # candidates + metadata json
│   └── render/<job_id>/
└── models/
    ├── active.json
    ├── sprite/<model-id>/
    └── text/<dependency-id>/
```

`object.json` (`ObjectMeta`): `id`, `name`, `prompt`, `spriteId`, `category`, `view`, `createdAt`, `updatedAt`, `actions[]`, plus `packId`/`packName`/`packType` (all `#[serde(default)]`, empty for singles; older files load unchanged). Each `ObjectAction`: `id`, `action`, `actionKey`, `custom`, `frames`, `durationMs`, `frameMs`, `createdAt`, `updatedAt`, `files[]`.

`pack.json` (`PackMeta`): `id`, `name`, `description`, `world`, `createdAt`, `updatedAt`. Pack ids are generated `pack-<slug>-<hash>` and validated with `validate_component`; object ids under a pack are `pack_id` + asset slug + hash, validated under `assets/objects/`. `save_pack` validates all assets (name, fixed `packType` taxonomy, base64 source, category derived from type when missing) before writing any files; each accepted asset becomes a normal object directory with `actions=[]` and pack fields. `list_packs` computes `objectCount` by scanning object metas. `update_object_source` only touches `source.png` and optional prompt/view/spriteId (validated), keeps id/name/category/pack fields, and bumps `pack.json.updated_at`. Deleting the last object of a pack leaves `pack.json` on disk but `list_packs` counts it as 0 and Library hides empty packs.

`save_export` resolution order:

1. If payload `object_id` matches an existing object (`id`, `name`, or directory name) → use it.
2. Otherwise resolve by `sprite_id`, then adopt legacy objects by matching prompt + source bytes; otherwise create a new object id `slug(prompt)-hash(sprite_id)`.
3. It writes `source.png`, fills empty `spriteId`/`category`/`view`, writes artifacts into `actions/<action_id>/`, rewrites `sheet.json` (`object`, `action_id`) and updates/creates the action entry with ordered files (`strip.png`, `sheet.json`, `preview.gif`).

This is how “Generate motion” on a Library object appends to the same object: the frontend sends `objectId: attached.id`.

### 4.3 Models (`app/src-tauri/src/models.rs`)

Catalog (`catalog()`):

- `solstice-62m-pixel-art` — Solstice 62M, repo `ThalisAI/solstice-62m-pixel-art`, Apache-2.0, selective `SOLSTICE_PATTERNS` (teacher/student 20-step + LICENSE/README), dependency `solstice-prism-60m` downloaded with `PRISM_PATTERNS`.
- `pixelsprite-canvas-v3` — Sprite Canvas v3, repo `ihor-umanets/pixelsprite-canvas-v3`, CC BY-NC 4.0, dependency MiniLM-L12-v2.
- `qwen3-4b-instruct-2507-4bit` (category `planner`, UI label "Planning (motion / packs)") — Qwen3 4B Instruct 2507 MLX 4-bit, repo `mlx-community/Qwen3-4B-Instruct-2507-4bit`, Apache-2.0, ~2.3 GB, selective `PLANNER_PATTERNS` (config, weights, tokenizer, chat template); optional local motion + pack planner, with rule fallback when missing.

Data lives in `~/.pixtorm/models/{sprite,text,planner}` with `active.json` storing `{ category: model_id }`. Downloads invoke `engine/py/model_manager.py` via a discovered Python interpreter (`PIXTORM_SPRITE_PYTHON` / `PIXTORM_SOLSTICE_PYTHON` / `PIXTORM_PLANNER_PYTHON` → `.venv-sprite/bin/python` → `$HOME/ComfyUI/.venv/bin/python` → `python3`), parse progress lines, and import snapshots from the HF cache when already present. All model mutation is serialized with module-level mutexes.

### 4.4 Worker client (`app/src-tauri/src/engine/`)

- `protocol.rs`: `RpcRequest/Response`, `EngineEvent` (progress optional `asset_id`/`status`), method constants (`engine.status`, `sprite.generate`, `motion.plan`, `pack.plan`, `pack.generate`, `solstice.animate`, `solstice.turnaround`, `solstice.expression`, `job.cancel`).
- `worker.rs` (`StdioWorkerClient`): locates `pixtorm-engine` (`PIXTORM_ENGINE_BIN` → packaged resources next to the app executable / macOS `Resources/engine/pixtorm-engine` → repo build `engine/target/release`, then debug), spawns it with piped stdio; a reader thread parses notifications/responses; `pending` maps request ids to channels, `events` maps job ids to event sinks. If the worker returns `method not found:`, it restarts the worker and retries once (supports stale long-running workers). `call()` maps raw results: `sprite.generate` → `Candidate[]`; `pack.plan` passes through the planner JSON; `pack.generate` → `{assets: [{id, status, error, candidates: Candidate[]}], model, timingMs, parallel, batchSize, batches}` (candidate files read to data URLs, per-asset errors preserved); `motion.plan` passes through the planner JSON (`source`, `profile`, `actions`); `solstice.animate`, `solstice.turnaround` and `solstice.expression` → `RenderResult` (reads frame PNGs into data URLs, computes unique frame count, builds `plan`/`planBundle`/`qa` including `loop`, `experimental`, `recipe`, `palette_lock`, `mask_source`, `pivot`, `views`, `expressions`, and `inbetween` metadata when present). Action/actionKey come from `result.motion` (falling back to `params.motion`), except planned/custom actions (`motion: "custom"`) which map to `actionKey: "custom"`, `custom: true`, and `action: result.label || params.pose_plan.label`, with `plan.label`/`plan.custom_plan` recorded; sheet methods map to stable ids `turnaround` / `expression`.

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

- `engine.status`: worker metadata (“Pixtorm Engine · Rust Worker”) and Solstice/planner model availability.
- `sprite.generate`: requires `prompt`, optional `n` (1–16), `seed`, `category`, `view`, `job_id`. Writes candidates into `~/.pixtorm/cache/sprites/` (via `PIXTORM_HOME` or `~/.pixtorm`). Routes to:
  - `Kind::Solstice` when `active.json` sprite is `solstice-62m-pixel-art` or no active id is set and Solstice is installed.
  - `Kind::Sprite` otherwise (optional Sprite Canvas v3 + MiniLM).
- `motion.plan`: requires `prompt`, optional `category` (character), `view`, `instruction` (free-form custom motion), `job_id`. Routes to `Kind::Planner` (`planner_sidecar.py`) with `model_dir` resolved from `PIXTORM_PLANNER_MODEL` or `~/.pixtorm/models/planner/qwen3-4b-instruct-2507-4bit` (empty when missing → rules fallback). Returns the planner JSON directly (`source: llm|rules`, `profile`, `actions[]` with `id/label/intent/description/poses/sequence/frameMs/loop`, `timingMs`).
- `pack.plan`: requires `world` (trimmed paragraph), `job_id`; routes to `Kind::Planner` with the same `model_dir` resolution. Returns `{source: llm|rules, name, description, world, assets: [{id, name, type, category, prompt, view}], timingMs}` (12–16 assets). Progress stages: `Planning pack`, `Validating pack`, `Planned pack`.
- `pack.generate`: requires `assets` (`[{id, prompt, category, view}]`, max 32, prompt required), optional `n` (1–8, default 4), `seed`, `batch_size` (1–32, default 8), `job_id`. Writes candidates to `cache/sprites/` with prefix `pack-<job>-<seed>`. Routes like `sprite.generate`: Solstice sidecar by default (batched forward), Sprite Canvas v3 otherwise. Progress `notify` may include `asset_id` and `asset_status`; `emit_sidecar_progress` forwards them as `asset_id`/`status` on `job.progress`. Returns per-asset status/candidates, model, timing_ms, parallel, batch_size, batches.
- `solstice.animate`: requires an existing sprite (`sprite_path`, or `sprite_id` under `cache/sprites/`); requires Solstice + Prism; forwards motion/options/out_dir plus `palette_lock`, `expression`, `seed`, `pose_plan`, `inbetween`, `inbetween_model`, `mask_path`, `query_caption`, `smear`, `pivot`, `repair`, `window_end` to the Solstice sidecar; returns its JSON result plus `sprite_path`. Output dir defaults to `~/.pixtorm/cache/render/<job_id>/` or provided `out_dir`.
- `solstice.turnaround`: requires sprite + prompt + Solstice/Prism; forwards `views`, `window_end`, `mirror`, `reroll`, `frame_ms`, `seed`, `out_dir`; output layout matches `solstice.animate`.
- `solstice.expression`: requires sprite + prompt + Solstice/Prism; forwards `expressions`, `method`, `head_fraction`, `threshold`, `palette_snap`, `frame_ms`, `seed`, `out_dir`; output layout matches `solstice.animate`.
- `job.cancel`: returns `{cancelled:false}` (synchronous sidecar calls are not interruptible).

`sidecars.rs` lazily spawns and keeps one persistent child per kind (`Sprite`, `Solstice`, `Planner`, `CopyAnim`) with `PYTHONUNBUFFERED=1`, offline HF/transformers env flags, and forwards sidecar notifications into `job.progress`. Python interpreter discovery: `PIXTORM_<KIND>_PYTHON` → `.venv-sprite/bin/python` → `$HOME/ComfyUI/.venv/bin/python` → `python3`.

### 5.2 Sidecar protocol (`engine/py/sidecar_common.py`)

Same line-delimited JSON-RPC shape as the worker. Sidecars receive `{"id","method","params"}`, emit progress with `emit({"stage":...,"percent":...,"message":...})` which becomes `{"notify":{...}}` on stdout, and return `{"id","result"}`. `serve()` redirects Python `print()` to stderr so model logs cannot corrupt the protocol stream.

### 5.3 Solstice sidecar (`engine/py/solstice_sidecar.py`)

- Imports vendored `pixelart` from `engine/py/vendor/solstice_nodes/` and runs on PyTorch/MPS when available (`PIXTORM_SOLSTICE_DEVICE` overrides).
- Resolves model/text dirs from params (`model_dir`, `text_dir`) or env/cache fallbacks (`PIXTORM_SOLSTICE_MODEL`, `PIXTORM_SOLSTICE_TEXT`).
- `sprite.generate`: loads student-20-step backend + Prism text encoder, samples `n` 32×32 RGBA candidates, writes `candidate.png` + metadata JSON to `out_dir`, emits progress stages.
- `pack.generate`: generates 4 static candidates for many assets in bounded GPU batches. `get_text()` provides `encode_many()` (all captions encoded in one Prism forward); `pack_common.batch_assets()` groups assets so each batch has ≤ `batch_size` candidate rows (default 8 = 2 assets × 4); per-row conditioning tensors are stacked along the batch dimension and each row gets deterministic noise from `seed + asset_index*n + candidate_index` via `init_noise`; one `sampling.sample` call samples the whole batch (`shape=(rows,4,32,32)`), then `to_rgba` + PNG/meta writes. Emits `Generating pack` with `asset_id`/`asset_status` (`generating` before a batch, `done` after). If a batch raises, `run_batch()` splits it recursively (`split_batch`) and retries each half; a single failing asset is returned as `{status:"error", error}` without aborting the rest. Returns `{assets, model, timing_ms, parallel:true, batch_size, batches, candidates_per_asset}`. Candidate metadata includes `asset_id`. Measured on M1 Pro 32GB: 14 assets × 4 candidates = 34.9s cold / 27.4s warm with batch_size 8 vs 57.3s sequential `sprite.generate` ×14; warm batch sizes 4/8/16 = 32.3/28.5/27.0s.
- `solstice.animate`:
  - Reads source sprite, resizes to 32×32 if needed, emits loading 5%.
  - Dispatches through `engine/py/motion_recipes.py`: `get_recipe(motion)` → `validate_request` (views/categories/frames) → `run_motion`. Each `RECIPES` entry declares `views`, `categories`, `frame_options`/`default_frames`, `frame_ms`, `loop`, `palette_lock`, `transforms`, `repaint`, `experimental` and `description`.
  - Legacy recipes preserve output: `static` → one frame; `walk`/`hop` → `sol_walk.walk(...)` with frames 4/6/8, kind, method (`shear`/`redraw`), facing (redraw = 12 candidates + RePaint, per-step progress); `idle` → `sol_idle.animate(...)` with idle modes and frames 2–4.
  - Local recipes (2026-12-27): `run` (reference-guided "left/right leg forward" poses alternating at 80 ms), `jump` (reference-guided crouch + tucked air poses with a 6-frame vertical arc), `hurt` (deterministic recoil shift/tilt + palette-locked flash, optional expression), `emote` (reference-guided emotional pose — cheer/slump/fists/hands up — with 1 px bob), `slash` (side: reference-guided windup, downward swing (weapon word from prompt, fallback sword) and follow-through), `cast` (reference-guided raised-hand and spell-release poses, loop back to base), `shoot` (reference-guided bow aim and release poses), `block` (reference-guided shield-up guard pose with 1 px breathing loop). These remain in the engine for compatibility/storage, but the Create UI now exposes character actions via the planner instead of this global menu.
  - `custom` recipe (planned motion): reads `pose_plan` (`poses` 1–4 strings, `sequence` of `"base"` or 1..N pose refs up to 12 frames, `frameMs` 60–200, `loop`, `label`/`id`), clears view phrases from pose text, draws all poses with `pose_keyframes`, aligns/palette-locks pose frames, assembles frames from the sequence, optionally expands 1–2 in-between frames between consecutive different frames within a 12-frame budget (`params.inbetween`: `auto|off|deterministic|neural`, default `auto`), and returns `label`, `custom: true`, `custom_plan`, `inbetween` metadata (`method`, `model`, `inserted`, `transitions`), loop/frame_ms so the worker maps it to a Library custom action (`actionKey: "custom"`). `frame_ms` is unchanged by insertion, so duration grows with the inserted frames.
  - Every custom/planned frame path ends with the safety net: align to base baseline/x-centre, then palette lock when enabled (in-between generation also snaps its own output and re-aligns).
  - In-between generation (`engine/py/inbetween.py`): deterministic fallback = nearest-neighbour bbox morph of both poses into the interpolated silhouette bbox + colour blend + palette lock + base alignment (no model, no new colours); optional neural model = compact 32x32 UNet (699,388 params at `base_ch=24`, MPS/CPU, single deterministic forward pass) loaded from `~/.pixtorm/models/inbetween/inbetween-32/model.pt` or `PIXTORM_INBETWEEN_MODEL` (never bundled). `auto` uses the neural model when present and `meta.json` `default_enabled` is true, otherwise the deterministic fallback; in `auto` mode transitions whose opaque-union pixel change exceeds `AUTO_MAX_CHANGE=0.35` are skipped (clean key-pose cut, no ghosting) and reported as `skipped_transitions`; `neural` explicitly opts in; `off` skips insertion. Training/eval is `engine/py/train_inbetween.py` (local cache sprites/render triplets only; checkpoint under `~/.pixtorm/models/inbetween/`, gitignored).
  - Reference-guided poses use `recipe_ops.pose_keyframes`: each pose prompt is inserted before the view phrase, encoded with Prism, sampled from the same seed noise path with reference attention to the source sprite (`window_end` 0.6, PyTorch eager), snapped to the base palette, then translated so feet sit on the base baseline and silhouettes share an x-centre. `seed` comes from the selected candidate (0 for Library-attached objects).
  - `palette_lock` defaults on for motion recipes: frames are snapped to the base sprite palette. `run`/`jump`/`emote`/`slash`/`cast`/`shoot`/`block`/`hurt` are stable local recipes; only `expression` remains experimental (4–6 px full-body faces).
  - Writes `frame_XX.png` (32px), `strip.png` (192px per frame, 4px gap, stride 196), `preview.gif` (192px, per-recipe `frame_ms`; legacy 120ms), emits “saving motion” 92%, returns paths, counts, duration, timing, `loop`, `experimental`, `palette_lock`, `recipe` and recipe metadata.
- `solstice.turnaround`: calls vendored `turnaround.draw` with the source sprite frozen as `front` anchor, reference attention (`window_end` 0.6), optional mirror and reroll; returns views in atlas order as 32×32 frames with the same strip/GIF layout (`frame_ms` 350 default), plus `views`/`labels`.
- `solstice.expression`: calls vendored `expressions.draw` (reference/inpaint/flowedit) with palette snap on by default; default subset `happy,sad,angry,surprised`; returns expression frames in the same strip/GIF layout (`frame_ms` 350 default), plus `expressions`/`face_pixels`.
- Equip helpers from vendored `pixelart.equip` (Item Mask, Inpaint, Item Extract, Paper Doll, palette hooks) remain wrapped/importable via `engine/py/recipe_ops.py` (`item_mask`, `prepare_action_mask`, `inpaint_masked`, `item_extract`, `paper_doll`). The action recipes no longer cut and rotate raster limbs (that produced detached pixels on 32×32); they draw whole reference-guided poses through `pose_keyframes` instead.
- Vendored snapshot: `engine/py/vendor/solstice_nodes/` synced from `thalismind/comfyui-pixel-art-nodes` `v0.4.0-48-g7a409b6` (`7a409b68`, 2026-12-26); `LICENSE`/`NOTICE` preserved. Local patches: `walk.py::rescale` hop-clamp fix (verified still missing upstream and re-applied) and local `walk.py::walk(..., progress=None)` callback extension used for redraw progress.

### 5.4 Motion planner sidecar (`engine/py/planner_sidecar.py`)

Local-only character motion + pack planner. Method `motion.plan` accepts `prompt`, `category`, `view`, optional `instruction` (custom motion text), and `model_dir`.

- With a complete planner model dir and `mlx_lm` importable, it loads Qwen3 4B Instruct MLX 4-bit (lazily, kept warm in the sidecar) and prompts it (greedy decoding) for a `profile` (`species`, `body`, `gear`, `abilities`) plus 4–5 actions (`id`, `label`, `intent`, `description`, `poses` 3–4 short whole-body pose phrases, `sequence`, `frame_ms`, `loop`), or exactly one action for a custom instruction. The prompt explicitly requires 3–4 key poses with a clear progression (never 2) and 2–12 sequence entries.
- Output is parsed and strictly normalized before reaching the frontend: JSON fences stripped; ASCII-only text; view words removed from poses; profile `gear` derived from the prompt/instruction (not trusted from the model); any action mentioning equipment not present in the prompt's detected gear is dropped (so a fox never gets a sword/shield/bow/staff); intents normalized; sequences validated/clamped to 2–12 frames (`"base"`, 1..N), one-shots forced to start/end with `"base"`, `frame_ms` clamped 60–200; duplicate ids deduped; non-Latin description garbage cleaned.
- If the planner model is missing/incomplete, `mlx_lm` is not installed, generation fails, or validation leaves too few actions, it falls back to `rules_plan()` — a deterministic character-aware rule table (quadruped/winged/blob/serpent/floating/construct/biped × detected gear; e.g. fox → Run/Pounce/Tail Wag/Cheer; knight+sword+shield → Run/Slash/Block/Cheer; mage+staff → Run/Cast/Ward/Cheer) with `source: "rules"`. Built-in rule actions have 3–4 key poses (fox Run 3, Pounce 4 incl. push-off, Tail Wag 3, etc.) with valid 2–12 frame sequences; custom instructions under fallback become one action using the instruction as a single pose.
- Emits progress notifications (`Loading planner`, `Planning motion`, `Validating plan`, `Planned motion`) forwarded as `job.progress`; returns camelCase JSON (`source`, `profile`, `actions`, `timingMs`). Requires `mlx-lm` (in `engine/requirements.txt` for macOS arm64); offline flags prevent any network access.

**Pack planning (`pack.plan`)** shares the same sidecar/model:

- `PACK_SYSTEM_PROMPT` asks for one JSON object `{name, description, assets[]}` with 12–16 assets, each `{id, name, type, prompt, view}`, English 32×32 visual prompts sharing a consistent world style and ending with a view phrase, `view` in `front|side|back`.
- `normalize_pack_plan(raw, world, source)` in `planner_sidecar.py` validates strictly: ASCII cleanup, names/descriptions truncated, each asset type normalized via `pack_common.normalize_pack_type` (aliases mapped, keyword inference via `infer_pack_type`, otherwise rejected); view validated/inferred (`default_view`: vehicle → side, rest → front) and stripped/re-appended to the prompt; unique kebab-case ids deduped (`-2` suffix); max 16 assets; if fewer than 12 valid assets, rules assets are appended until 12 (if still <12 → fallback); category mapped (`pack_common.pack_category`); world preserved (up to 2000 chars).
- `rules_pack_plan(world)` is the deterministic model-free fallback: keyword-matched themes (winter, forest, dungeon, ocean, village; village assets reused as `Adventure Pack` when nothing matches) each define 15 assets, one per taxonomy type, with localized ASCII name + prompt + shared style phrase + view suffix; returns `source: "rules"` and 15 assets.
- `handle_pack_plan` requires non-empty `world`, tries `llm_pack_plan` when `model_dir` is set (emits `Planning pack` 20% / `Validating pack` 85%, max_tokens 1800), falls back to rules on missing/invalid/timeout/exception, emits `Planned pack` 100% with source + asset count, and returns `{source, name, description, world, assets, timingMs}`. Model-free tests live in `test_pack.py`.

### 5.5 Sprite sidecar (`engine/py/sprite_sidecar.py`)

Optional static model adapter: loads vendored `pixelsprite` + MiniLM text encoder, returns 32×32 candidates via the same `sprite.generate` method. Requires `PIXTORM_SPRITE_MODEL_DIR` / `PIXTORM_SPRITE_TEXT_DIR` or local/HF-cache paths; device override `PIXTORM_SPRITE_DEVICE`. Also implements `pack.generate` as a same-shape fallback when Sprite Canvas is active: sequential per asset inside one engine call, per-asset progress events (throttled), per-asset error capture, `parallel: false`.

### 5.6 Model downloader (`engine/py/model_manager.py`)

Invoked by Rust as a subprocess with repo/job arguments. Probes `huggingface.co` then `hf-mirror.com` (overrides `PIXTORM_HF_ENDPOINT` / `PIXTORM_HF_ENDPOINTS`), supports `allow_patterns` for selective downloads, prints JSON progress lines consumed by `models.rs`.

## 6. End-to-End Flows

### 6.1 Generate candidates and save a static sprite

1. CreateView validates `prompt`, sets `generating`, calls `engine.generateSprites({ prompt, n:8, category, view, jobId })`.
2. Tauri `engine_call('sprite.generate')` → Rust worker routes to Solstice or Sprite sidecar.
3. Sidecar writes candidates to `~/.pixtorm/cache/sprites/`, emits progress notifications; Tauri maps lines into `job.progress`; worker maps result paths to `data:` URLs.
4. User selects a candidate; Step 3 shows planner-derived character suggestions while planning runs in the background (base actions are available immediately).

### 6.2 Plan character motion, generate frames, preview, accept/reject

1. On candidate selection / Library attach for `character`, CreateView calls `engine.planMotion({ prompt without view suffix, category, view, jobId })`; the worker routes `motion.plan` to the planner sidecar, which returns `profile` + `actions` (AI when the planner model is installed, rule fallback otherwise). Suggestions render as chips with labels/descriptions; the user can also type a custom motion sentence.
2. To generate, CreateView calls `engine.animate({ spriteId, spritePath?, seed, prompt: captionText(), category, view, motion: 'custom', options: { paletteLock, plan }, jobId })`. For custom text, it first calls `planMotion({..., instruction })` and animates `actions[0]`; progress stages show planning then drawing.
3. Worker calls `solstice.animate`; the sidecar loads Solstice teacher + Prism, draws the plan's poses with reference attention, assembles the sequence, and writes frames/strip/GIF in `~/.pixtorm/cache/render/<job_id>/`, emitting progress.
4. Tauri maps result to `RenderResult` (custom actions: `actionKey: "custom"`, `custom: true`, `action: label`); CreateView enters result state, plays preview, and `resultTitle` shows the plan label.
5. **Reject** clears `result`. **Accept** builds `LibraryRequest` (caption prompt, action, spriteId, `objectId: attached?.id ?? result.objectId`, category, view, frame stats, source/strip/gif data URLs, plan bundle, QA) and invokes `save_export`; CreateView clears result and shows “Added to Library”; App bumps `libraryTick`.

### 6.3 Basic/sheet motions (legacy + base actions)

`walk`/`hop`/`idle`/`hurt`/`run`/`jump`/`emote`/`slash`/`cast`/`shoot`/`block`/`turnaround`/`expression` remain available through `solstice.animate`/`solstice.turnaround`/`solstice.expression` with the same `RenderResult` flow; the UI exposes them as Basic actions and sheets.

### 6.4 Continue motion for an existing Library object

1. Library row `＋ Generate motion` calls `onGenerateMotion(object)` → App sets `attachRequest` and navigates to Create.
2. CreateView loads prompt/category/view (from metadata or heuristics), creates one selected candidate from `object.thumbSrc`, enables Step 3, and requests planner suggestions for the attached character (seed 0 since Library objects do not store a seed).
3. Generating a suggestion/custom motion calls `solstice.animate` with `motion: 'custom'` and the selected `pose_plan`; on Accept, `objectId = attached.id` is sent to `save_export`, which hits step 1 of its resolution order and appends/updates the action on the same object (custom label → stable `custom-<slug>-<hash>` action id via `storage.rs`; base actions keep their fixed ids `walk`/`hop`/`idle`/`static`/`hurt`/`turnaround`/`expression`; legacy fixed ids still resolve if present in old `sheet.json`).

### 6.5 Model download

1. ModelsView invokes `download_model(category, id)`.
2. Rust spawns `model_manager.py` with repo/patterns/dest; receives JSON progress lines and forwards `model://progress` events.
3. On success, Rust verifies required files, installs dependency (Prism for Solstice, MiniLM for Sprite Canvas v3), updates model list; `activate_model` writes `active.json`.

### 6.6 Plan, generate and save a static pack

1. PacksView Step 01 calls `engine.planPack({world, jobId})` → `pack.plan` → planner sidecar (Qwen3 4B when installed, else rules) → 12–16 assets with `type`/`category`/`prompt`/`view`; Step 02 previews the plan; `Generate all` calls `engine.generatePack({assets: [{id, prompt, category, view}], n: 4, jobId})` once.
2. `pack.generate` routes to Solstice (default) → batched GPU candidate generation (4 per asset, per-asset progress notifications) → sidecar JSON result; worker `map_pack_generate` maps candidate paths to data URLs and preserves per-asset errors; frontend updates grouped cards as progress/result arrives. Single-asset Regenerate/Retry calls the same `pack.generate` with one asset (or failed subset).
3. `Accept selected` builds `SavePackRequest` (only included assets with generated candidates, selected candidate src + normalized prompt, type/category/view) → `storage.savePack` → Tauri `save_pack` writes `assets/packs/<pack_id>/pack.json` and one object directory per asset (`source.png` + `object.json` with `packId`/`packName`/`packType`, `actions: []`); App bumps `libraryTick`; PacksView shows success + Open Library. `Discard all` saves nothing.

### 6.7 Refine a pack asset from Library

1. Expanding a pack groups assets by `packType`; a pack asset's `Regenerate` chip opens `AssetRefineModal` with prompt base (view suffix stripped) + view.
2. `Generate 4 candidates` calls `engine.generateSprites({prompt: base + ", view view", n: 4, category: object.category || heuristic, view, jobId})` → active static model; user picks a candidate (default 0), `Apply` calls `storage.updateObjectSource` → `update_object_source` (path-validated under `~/.pixtorm/assets/objects/`), writes `source.png`, updates prompt/view/spriteId, keeps id/name/category/pack fields, bumps pack `updated_at`, returns refreshed rows; Library updates list and pack counts. Cancel leaves the object untouched.

## 7. Storage Formats

- **Strip geometry**: 32×32 frames upscaled nearest-neighbor to 192×192 with 4px transparent gap (`FRAME_SIZE=192`, `FRAME_STRIDE=196`).
- **GIF**: 192×192 per frame, transparent, `duration=frame_ms` (legacy motions 120ms; run 80ms, jump/hurt/slash/shoot 90ms, cast 110ms, emote/block 140ms, planned motion uses the plan's `frameMs` 60–200, turnaround/expression sheets 350ms), loop forever.
- **sheet.json**: built by `buildSheetJson()` in frontend storage types; Rust injects `object` and `action_id` before writing. Contains format `pixtorm-sheet/v1`, prompt, action, frames, duration, QA, and `plan` (includes `loop`, `experimental`, `recipe`, `palette_lock`, `mask_source`, `pivot`, `label`/`custom_plan` for planned actions, and `views`/`expressions` for sheets).
- **Candidate metadata**: sidecar writes a sibling `.json` for each sprite (`prompt`, `category`, `view`, `seed`, model info; pack candidates also include `asset_id`).
- **Pack storage**: `assets/packs/<pack_id>/pack.json` (`PackMeta` camelCase: `id`, `name`, `description`, `world`, `createdAt`, `updatedAt`) plus normal object folders with `packId`/`packName`/`packType`; `source.png` is one selected 32×32 candidate PNG; no `actions/` entries until motion is generated later.
- **Image data transfer**: Rust worker/client converts local PNG/GIF paths to base64 `data:` URLs for the webview; requests back to Rust send base64 for `source_png_b64`, `strip_png_b64`, `gif_b64`.

## 8. Licensing Boundaries

- Repository code: MIT (`LICENSE`).
- Vendored code: `engine/py/vendor/solstice_nodes/` (ComfyUI Pixel Art Nodes, Apache-2.0 with LICENSE/NOTICE; synced to `v0.4.0-48-g7a409b6` / `7a409b68`, 2026-12-26, with local `walk.py` fixes) and `engine/py/vendor/pixelsprite/` (Apache-2.0; LICENSE included).
- Runtime-downloaded weights keep their own terms: Solstice 62M Apache-2.0; Prism Gemma Terms; MiniLM Apache-2.0; Sprite Canvas v3 CC BY-NC 4.0 (non-commercial); Qwen3 4B Instruct 2507 MLX 4-bit Apache-2.0 (optional planner). The optional in-between model is trained locally from the user's local sprites/render frames and is never downloaded or bundled. See `THIRD_PARTY_NOTICES.md`.

## 9. Verification

```bash
# Frontend types + production build
cd app && pnpm check && pnpm build

# Tauri Rust tests (23 passed, 1 ignored by default)
cd app/src-tauri && cargo test

# Engine worker build / tests
cd engine && cargo build --release && cargo test

# Real model end-to-end (requires Solstice 62M + Prism in ~/.pixtorm/models)
cd app/src-tauri && cargo test --lib engine::worker::tests::real_solstice_end_to_end -- --ignored

# Python syntax sanity
python3 -m py_compile engine/py/*.py engine/py/vendor/solstice_nodes/pixelart/*.py

# Python recipe/unit tests (needs torch/numpy/Pillow/scipy in the selected interpreter)
python -m unittest discover -s engine/py -p 'test_*.py'

```

## 10. Extension Points

- **Add a planned motion behavior**: tune `SYSTEM_PROMPT`/validation/rules in `engine/py/planner_sidecar.py`; planned actions flow through `motion_recipes.py::custom` (`pose_plan`), `engine/src/main.rs` (`motion.plan`, `pose_plan` forwarding), `worker.rs::map_animate` (custom action mapping) and `CreateView.svelte` suggestion/custom UI. Legacy fixed motions still use `MotionRecipe` entries (keep them if needed for compatibility).
- **Add a static model**: add a `CatalogModel` entry (+ optional dependency) in `app/src-tauri/src/models.rs`, add UI description in `ModelsView.svelte`/`i18n.svelte.ts`, and ensure routing/sidecar support in `engine/src/main.rs`.
- **Add an engine method**: add constant in `app/src-tauri/src/engine/protocol.rs`, handler in `engine/src/main.rs`, mapping in `worker.rs`, and frontend method in `lib/engine/*`. Rebuild `pixtorm-engine`.
- **Add a storage field**: update `ObjectMeta`/`ObjectAction`/`SaveExportPayload`/`SavePackPayload`/`UpdateObjectSourcePayload` in `storage.rs` with `#[serde(default)]` for backwards compatibility, then corresponding TypeScript types and UI.
- **Packs**: planner prompt/validation/rules live in `engine/py/planner_sidecar.py` (`PACK_SYSTEM_PROMPT`, `normalize_pack_plan`, `rules_pack_plan`), taxonomy/batching in `engine/py/pack_common.py`, batched generation in `solstice_sidecar.py::handle_pack_generate` (and sequential fallback in `sprite_sidecar.py`), UI in `PacksView.svelte`/`LibraryView.svelte`/`AssetRefineModal.svelte`. Packs are static-only: do not add motion generation inside the Packs flow; extend via the existing Library `Generate motion` path.

Known limitations: Packs are static-only (no motion in the Packs flow; saved assets can generate motion later from Library) and their planner reuses the optional local Qwen3 model with deterministic themed rules fallback; Solstice pack generation batches ~2 assets (8 candidate rows) per forward by default (14×4 ≈ 27–35s on M1 Pro, ~1.6–2.1× vs sequential) while Sprite Canvas fallback is sequential inside one call; pack generation/refinement cannot be cancelled mid-call; pack prompts/quality vary and subtle assets (effects/terrain) can be abstract at 32×32; character motion suggestions are produced by a local planner (Qwen3 4B MLX 4-bit when installed; deterministic rule fallback otherwise, so quality/coverage is lower without the planner model); planner output is validated/dropped when it invents equipment not in the character prompt, but free-form instructions and pose generation still vary with the candidate seed (Library-attached objects use seed 0) and can add props when the custom instruction explicitly names them; planning takes ~5–15 s on M1 Pro (cached sidecar, greedy); custom motions are character-only; `expression` stays experimental (4–6 px full-body face readability at 32×32); the planner requires `mlx-lm` on macOS arm64 (`engine/requirements.txt`) but falls back to rules if unavailable; `jump` headroom is limited on full-height 32×32 sprites (air poses tuck legs and lift at most 3 px); in-between frames are palette-locked and grounded but neither the deterministic bbox morph nor the small neural model infers articulation, so large real key-pose transitions can show ghosting/smearing (the neural model was trained on smooth local transforms plus cached render triplets and is opt-in by `meta.json` quality gate if it is ever worse than the fallback); Python runtime is not bundled (expects local torch/transformers/mlx-lm environment); no checksum verification for model downloads; macOS/MPS is the primary tested platform.
