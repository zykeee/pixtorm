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

1. **01 Describe**: object type (Character / Item / Scene), view (Front / Side / Back), empty prompt textarea with placeholder; the dice button fills a random prompt from the 50 built-in presets for the current object type (no model call). Generate supports `⌘/Ctrl + Enter`.
2. **02 Choose sprite**: progress and skeleton placeholders while generating, then 8 candidates. Step 1 remains editable and regeneratable while no candidate is selected and no result exists.
3. **03 Motion**: motion options depend on object type (character: walk/hop/idle; item: idle/static; scene: static, plus idle when prompt keywords match). Advanced options: frames, facing, body kind, method, idle sub-mode. The result is shown inline in Step 03 (no separate Step 4):
   - Preview supports play/pause, frame stepping, and onion skin.
   - **Accept**: saves `strip.png` / `sheet.json` / `preview.gif` plus source to Library and offers “Open Library”.
   - **Reject**: discards the result and returns to motion options.
   - Clicking the selected candidate again deselects it, returning to the unselected state and unlocking Step 1.
4. **Shortcuts**: `⌘/Ctrl + Enter` triggers Generate in Describe and Generate motion in Motion (when no result exists). Entering Create focuses the current actionable control; switching tabs preserves Create state.

### Library

- Assets grouped by object; shows thumbnail, inline-editable display name, prompt, action chips, and update time.
- Object actions: preview, open folder, clear (with confirmation); the action row has a dashed `＋ Generate motion` chip that jumps to Create with the object’s source sprite loaded in Motion. Accepting appends the action to the same object.
- Preview modal: switch actions and play GIF or frame strip; open action/object folder; clear a single action.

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
│   ├── object.json                  # id/name/prompt/spriteId/category/view/actions[]
│   └── actions/<action>/
│       ├── strip.png                # 192px per frame, 4px gap
│       ├── sheet.json
│       └── preview.gif
└── cache/
    ├── sprites/                     # candidate PNGs + .json metadata
    └── render/<job_id>/             # Solstice motion frames, strip, gif
```

A legacy `~/.pixelcraft/` directory is migrated to `~/.pixtorm/` automatically on first start.

## Engine Boundary

```text
UI (Svelte)
  │ status / generateSprites / animate / cancel
  ▼
TauriEngineClient → invoke('engine_call') / engine_status / engine_cancel
  ▼
StdioWorkerClient (src-tauri/src/engine/worker.rs)
  │ line-delimited JSON-RPC 2.0 over stdin/stdout
  ▼
engine/target/release/pixtorm-engine
  ├── sprite.generate → solstice_sidecar.py or sprite_sidecar.py
  └── solstice.animate → solstice_sidecar.py (walk/hop/idle/static)
```

- Frontend interface: `src/lib/engine/types.ts` (`EngineClient`).
- Browser fallback: `UnavailableEngine`.
- `sprite.generate`: routes to the Solstice sidecar when the active sprite model in `models/active.json` is `solstice-62m-pixel-art`; otherwise uses the Sprite Canvas sidecar.
- `solstice.animate`: always uses Solstice 62M + Prism + vendored Pixel Art Nodes and produces 32×32 frames plus 192px strip/GIF; progress notifications become `job.progress` events.
- Result mapping lives in `engine/worker.rs::map_animate()`; `solstice.animate` accepts `sprite_path` so Library objects can reuse `source.png` directly.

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
        ├── CreateView.svelte
        ├── LibraryView.svelte
        ├── ObjectPreview.svelte
        └── ModelsView.svelte
app/src-tauri/src/
├── lib.rs
├── commands.rs
├── storage.rs                       # ~/.pixtorm reads/writes, migrations, rename, delete
├── models.rs                        # Model catalog / download / activation / dependencies
└── engine/{protocol.rs,worker.rs}
app/src-tauri/icons/                 # App icons (icns/ico/png/svg)
```

## Known Limitations

- Motion is limited to Solstice walk / hop / idle / static; there is no slash/cast/dodge/jump or VFX.
- The desktop app depends on a local Python inference environment (defaults to `$HOME/ComfyUI/.venv/bin/python`, or `PIXTORM_SOLSTICE_PYTHON` / `PIXTORM_SPRITE_PYTHON`); no standalone runtime is bundled yet.
- Model downloads probe `huggingface.co` / `hf-mirror.com` automatically; ModelScope is not integrated, and there is no sha256 verification.
- Legacy rig actions from older versions may still be previewable read-only in Library and are not converted to Solstice motions.
