# Pixtorm App

**Local-first pixel art studio. Fully offline.**

English | [简体中文](./README.zh-CN.md)

Tauri 2 + Rust + Svelte 5 + TypeScript + Vite desktop app: describe an object → generate candidates → choose a sprite → generate motion → preview and accept/reject → save to Library. All inference runs locally; models are downloaded on demand.

## Quickstart

```bash
# From the repo root: Python sidecar environment
python3 -m venv .venv-sprite
.venv-sprite/bin/pip install -r engine/requirements.txt

cd app
source "$HOME/.cargo/env"
(cd ../engine && cargo build --release)
pnpm install
pnpm tauri dev
```

- Running `pnpm dev` in a browser has no Rust/Python backend and only shows a desktop-only notice.
- Use `pnpm check` / `pnpm build` / `cd src-tauri && cargo test` for validation; real-model end-to-end tests are described in `engine/README.md`.

## UI Overview

Sidebar: Pixtorm brand, Create / Library / Models (`⌘1/2/3` or `Ctrl+1/2/3`), language switch, `Pixtorm Engine` connection status.

### Create

A top segmented switch selects **Sprite** (existing static sprite + motion flow) or **Packs** (static asset packs). Both panes stay mounted so switching preserves state; keyboard handlers only fire for the active tab and mode.

**Sprite**:

1. **01 Describe**: object type (Character / Item / Scene), view (Front / Side / Back), empty prompt textarea with placeholder; the dice button fills a random prompt from the 50 built-in presets for the current object type (no model call). Generate supports `⌘/Ctrl + Enter`.
2. **02 Choose sprite**: progress and skeleton placeholders while generating, then 8 candidates. Step 1 remains editable and regeneratable while no candidate is selected and no result exists.
3. **03 Motion**: for characters, suggestions are derived per character via `engine.planMotion` (local Qwen3 4B MLX planner when installed, rule fallback otherwise) and shown as chips with labels/descriptions while planning; a free-form “Or describe a motion” input plans custom text on demand (e.g. “pounce forward and bite”). A separate Basic actions row keeps walk/hop/idle/hurt (all views), turnaround (all views) and expression (front/side). Item/scene keep idle/static (+ idle for matching scene keywords). Generating a suggestion or custom motion sends `motion: 'custom'` with the plan (`pose_plan`), and the selected candidate's seed. Advanced options: frames, facing, body kind, method, idle sub-mode, palette lock (default on), expression (hurt). `turnaround` and `expression` return the same preview/accept flow; planned actions save as Library custom actions using the planner label. The result is shown inline in Step 03 (no separate Step 4):
   - Preview supports play/pause, frame stepping, and onion skin.
   - **Accept**: saves `strip.png` / `sheet.json` / `preview.gif` plus source to Library and offers “Open Library”.
   - **Reject**: discards the result and returns to motion options.
   - Clicking the selected candidate again deselects it, returning to the unselected state and unlocking Step 1.
4. **Shortcuts**: `⌘/Ctrl + Enter` triggers Generate in Describe and Generate motion in Motion (when no result exists). Entering Create focuses the current actionable control; switching tabs preserves Create state.

**Packs** (static 32×32 sprites only):

1. **01 Describe the world**: a paragraph describing the setting. `Plan pack` (`⌘/Ctrl+Enter`) calls `engine.planPack` → `pack.plan` → local planner sidecar. Qwen3 4B plans 12–16 assets (id, name, fixed taxonomy `type`, English prompt, view) plus pack name/description; deterministic themed rules return 15 assets when the model/runtime is missing (`source: "rules"`). The frontend i18n labels the 15 types (character/animal/monster/item/weapon/armor/consumable/prop/plant/building/background/terrain/effect/vehicle/icon).
2. **02 Plan preview**: shows pack name/description, source chip, timing, and each asset row with type label, view and prompt; buttons to edit the world, re-plan, or **Generate all assets**. Each taxonomy type maps to an existing engine category: character/animal/monster → `character`; building/background/terrain → `scene`; everything else → `item`.
3. **03 Generate & choose**: calls `engine.generatePack` once for the whole pack (`pack.generate`), which generates 4 candidates per asset in bounded Solstice GPU batches (batch size 8 = 2 assets × 4 rows by default; real batched forward, not a serial loop). Progress notifications carry per-asset `asset_id`/`status` (`queued → generating → done/error`) plus overall stage/percent; failed assets are isolated (the sidecar splits failed batches and retries; frontend also allows retrying failed assets). Results are grouped by taxonomy type with section headers and counts. Each asset card shows an editable prompt, 4-candidate mini gallery (default candidate 0), include/exclude toggle, status chip, per-asset Regenerate (new 4 candidates, uses edited prompt) and Retry on failures. Toolbar: Select all / Deselect all / Discard all (no save, back to Step 01) / Accept selected. Accept calls `storage.savePack` (Tauri `save_pack`), shows a success state and bumps `libraryTick`; Open Library jumps to Library.
4. **Shortcuts**: `⌘/Ctrl + Enter` plans in Step 01 and generates in Step 02; Pack shortcuts only fire while Packs mode is visible.

### Library

- All / Packs / Singles filter tabs. Pack cards show cover thumbnails (up to 5), name, description, world snippet, asset count, updated time, open-folder and expand/collapse actions. Expanding a pack groups its assets by `packType` with localized type headers and counts.
- Both pack assets and singles use the same row: thumbnail, inline-editable display name, prompt, action chips, `＋ Generate motion` dashed chip (Tauri only), metadata, and header actions (Preview, Open folder, Clear). Pack assets additionally have a `Regenerate` action chip that opens an offline modal (`AssetRefineModal`): edit prompt/view, generate 4 candidates via `engine.generateSprites` (active static model), pick one, Apply (replaces `source.png` + prompt/view through `update_object_source`, keeping pack id/name and object id) or Cancel.
- Preview modal: switch actions and play GIF or frame strip; for static-only objects with no actions it shows `source.png`; open action/object folder; clear a single action.
- Rename calls `storage.renameObject`; Clear/Delete use confirmation and refresh pack counts.

### Models

- Only the static sprite category is present:
  - **Solstice 62M**: Apache-2.0; ~520 MB (teacher + student-20-step) with the Solstice Prism 60M text encoder (Gemma Terms).
  - **Sprite Canvas v3** (`pixelsprite-canvas-v3`): CC BY-NC 4.0; ~875 MB with the MiniLM text encoder.
- Supports concurrent downloads with per-row progress, activation switching, delete confirmation, and dependency cleanup.

## Storage Layout `~/.pixtorm/`

```text
~/.pixtorm/
├── models/
│   ├── active.json
│   ├── sprite/{solstice-62m-pixel-art,pixelsprite-canvas-v3}/
│   └── text/{solstice-prism-60m,minilm-l12-v2}/
├── assets/objects/<object>/
│   ├── source.png
│   ├── object.json                  # id/name/prompt/spriteId/category/view/packId/packName/packType/actions[]
│   └── actions/<action>/
│       ├── strip.png                # 192px per frame, 4px gap
│       ├── sheet.json
│       └── preview.gif
├── assets/packs/<pack>/
│   └── pack.json                    # id/name/description/world/createdAt/updatedAt
└── cache/
    ├── sprites/                     # candidate PNGs + .json metadata
    └── render/<job_id>/             # Solstice motion frames, strip, gif
```

Pack metadata is in `assets/packs/<pack_id>/pack.json`; accepted assets are normal object folders with `packId`/`packName`/`packType` fields (`#[serde(default)]` keeps older `object.json` files compatible). Tauri commands `save_pack`, `list_packs`, and `update_object_source` validate paths under `~/.pixtorm/`; `update_object_source` replaces only `source.png` + prompt/view/spriteId while preserving id/name/pack fields.

A legacy `~/.pixelcraft/` directory is migrated to `~/.pixtorm/` automatically on first start.

## Engine Boundary

```text
UI (Svelte)
  │ status / generateSprites / planMotion / planPack / generatePack / animate / cancel
  ▼
TauriEngineClient → invoke('engine_call') / engine_status / engine_cancel
  ▼
StdioWorkerClient (src-tauri/src/engine/worker.rs)
  │ line-delimited JSON-RPC 2.0 over stdin/stdout
  ▼
engine/target/release/pixtorm-engine
  ├── sprite.generate → solstice_sidecar.py or sprite_sidecar.py
  ├── pack.plan → planner_sidecar.py (Qwen3 pack planner + rules fallback)
  ├── pack.generate → solstice_sidecar.py or sprite_sidecar.py (static pack batch)
  ├── solstice.animate → solstice_sidecar.py (recipe registry: legacy walk/hop/idle/static + local actions)
  ├── solstice.turnaround → solstice_sidecar.py (front/left/right/back/three-quarter views)
  └── solstice.expression → solstice_sidecar.py (expression sheet)
```

- Frontend interface: `src/lib/engine/types.ts` (`EngineClient`).
- Browser fallback: `UnavailableEngine`.
- `sprite.generate`: routes to the Solstice sidecar when the active sprite model in `models/active.json` is `solstice-62m-pixel-art`; otherwise uses the Sprite Canvas sidecar.
- `pack.plan`: routes to the planner sidecar (`world` → 12–16 assets, pack name/description, `source: llm|rules`); validation is done in the sidecar (ASCII cleanup, dedupe ids, fixed taxonomy, view suffix, 12–16 clamp, rules fill).
- `pack.generate`: routes to Solstice by default (bounded GPU batches, 4 candidates per asset, per-asset progress fields `asset_id`/`status` in `job.progress`); Sprite Canvas v3 fallback runs the same result shape sequentially in one call. Worker `map_pack_generate` maps candidate paths to data URLs and preserves per-asset error statuses.
- `solstice.animate`: always uses Solstice 62M + Prism + vendored Pixel Art Nodes (dispatch via `engine/py/motion_recipes.py`) and produces 32×32 frames plus 192px strip/GIF; progress notifications become `job.progress` events.
- `solstice.turnaround` / `solstice.expression`: local view/expression sheets with the same artifact layout; palette lock defaults on for motion recipes.
- Result mapping lives in `engine/worker.rs::map_animate()`; `solstice.animate`, `solstice.turnaround` and `solstice.expression` accept `sprite_path` so Library objects can reuse `source.png` directly. Render results carry `loop`, `experimental`, `palette_lock` and `recipe` metadata into `plan`/`planBundle`/`sheet.json`.

## Key Files

```text
app/src/
├── App.svelte                         # Sidebar, persistent tabs, ⌘1/2/3, language, engine status
├── app.css
└── lib/
    ├── i18n.svelte.ts
    ├── models.ts
    ├── promptPresets.ts               # 50 built-in prompt presets
    ├── types.ts
    ├── engine/{types,tauriEngine,unavailable,media,index}.ts
    ├── storage/{types,tauriStorage,browserStorage,index}.ts
    └── components/
        ├── CreateView.svelte          # Sprite | Packs mode switch, sprite flow unchanged
        ├── PacksView.svelte           # Packs plan/generate/select/save UI
        ├── LibraryView.svelte         # filters (All/Packs/Singles), pack grouping
        ├── AssetRefineModal.svelte    # offline pack-asset prompt/view regenerate modal
        ├── ObjectPreview.svelte
        └── ModelsView.svelte
app/src-tauri/src/
├── lib.rs
├── commands.rs
├── storage.rs                       # ~/.pixtorm reads/writes, packs, migrations, rename, delete
├── models.rs                        # Model catalog / download / activation / dependencies
└── engine/{protocol.rs,worker.rs}
app/src-tauri/icons/                 # App icons (icns/ico/png/svg)
```

## Known Limitations

- Packs are static-only (no motion generation in the Packs flow). Pack planning reuses the optional local Qwen3 planner model (~21s cold on M1 Pro for 14 assets) and falls back to deterministic rules; Solstice pack generation batches 2 assets (8 rows) per forward by default (~27–35s for 14×4 vs ~57s sequential on M1 Pro), while the Sprite Canvas v3 fallback is sequential inside one call; generation/refinement cannot be cancelled while running. Pack assets may be simple at 32×32 (effects/terrain). Refined assets keep their original category/name/pack membership; prompt/view updates are only applied when non-empty.
- Character suggestions come from the local motion planner (`motion.plan`): Qwen3 4B Instruct MLX 4-bit (~2.3 GB, optional download) or deterministic rule fallback; planning takes ~5–15s on M1 Pro. Suggestions never invent equipment not present in the character prompt/custom instruction. Custom motion text is expanded into poses by the planner (or used as a single pose in rule fallback). Planned actions render with reference-guided pose keyframes (~6–16s on M1 Pro; outcome varies with the sprite seed). Only `expression` remains experimental (full-body faces are 4–6px at 32×32). Legacy fixed recipes `run`/`jump`/`emote`/`slash`/`cast`/`shoot`/`block` remain in the engine for saved actions but are no longer shown in the menu.
- The desktop app depends on a local Python inference environment (defaults to `$HOME/ComfyUI/.venv/bin/python`, or `PIXTORM_SOLSTICE_PYTHON` / `PIXTORM_SPRITE_PYTHON`); no standalone runtime is bundled yet.
- Model downloads probe `huggingface.co` / `hf-mirror.com` automatically; ModelScope is not integrated, and there is no sha256 verification.
- Legacy rig actions from older versions may still be previewable read-only in Library and are not converted to Solstice motions.
