# Pixtorm

**Local-first pixel art studio. Fully offline.**

English | [简体中文](./README.zh-CN.md)

<p align="center">
  <img src="./docs/screenshots/create.png" alt="Pixtorm Create view" width="49%" />
  <img src="./docs/screenshots/library.png" alt="Pixtorm Library view" width="49%" />
</p>

**Pixtorm** is a local-first pixel sprite and motion workbench: describe an object or a whole game world, generate 32×32 sprites (including full static asset **Packs** planned by a local LLM and generated in parallel), describe a custom character motion or use basic actions, create turnaround and expression sheets, and manage assets in a local Library. Everything runs on your machine; models are downloaded on demand and nothing is uploaded.

> Model research and selection rationale: [`RESEARCH.md`](./RESEARCH.md). System design: [`ARCHITECTURE.md`](./ARCHITECTURE.md). Contributor/agent guide: [`AGENTS.md`](./AGENTS.md). Early experiment code, scripts, weights, and outputs were removed from this repository.

## Repository Layout

```text
app/                 Tauri 2 + Svelte 5 + TypeScript desktop app
engine/              Rust stdio worker (pixtorm-engine) + Python model sidecars
README.md            This file
README.zh-CN.md      Chinese translation
ARCHITECTURE.md      Architecture and data flows
AGENTS.md            Contributor / coding-agent playbook
RESEARCH.md          Model evaluation and deprecated-approach conclusions
THIRD_PARTY_NOTICES.md  Third-party code and model licenses
CONTRIBUTING.md      Contribution guide
SECURITY.md          Vulnerability reporting policy
docs/screenshots/    UI screenshots used in this README
```

## Features

- **Create**: describe an object (Character / Item / Scene + Front / Side / Back) → generate 8 candidates → select a sprite → generate motion → preview and **Accept** to save to Library, or **Reject** to adjust and retry.
- **Packs** (Create → `Sprite | Packs`): describe a game world → the local Qwen3 planner plans 12–16 static assets across a fixed taxonomy (character/animal/monster/item/weapon/armor/consumable/prop/plant/building/background/terrain/effect/vehicle/icon; deterministic rules fallback when the planner model is missing) → Solstice generates 4 candidates per asset in bounded GPU batches (batched prompts/candidates; Sprite Canvas v3 falls back to one in-process pass per asset) → choose candidates per asset, include/exclude/regenerate single assets with editable prompts, then **Accept selected** to save all chosen assets as one pack. Packs are static-only for now.
- **Library packs**: filter All / Packs / Singles; pack cards show description, cover thumbnails and asset count, expand into assets grouped by pack type, and keep existing rename/preview/delete/generate-motion actions. Each pack asset can be refined offline: edit prompt/view, regenerate 4 candidates, pick one and replace its `source.png` while keeping pack membership/id/name.
- **Random prompt**: 50 built-in preset prompts grouped by object type (no model call).
- **Motion**: Solstice 62M + Prism 60M + Pixel Art Nodes render the frames. Characters keep basic actions (`walk`, `hop`, `idle`, `hurt`, `turnaround`, `expression`) plus a free-form custom motion sentence (e.g. “pounce forward and bite”) that is planned into poses on demand by the local planner (`engine/py/planner_sidecar.py`): Qwen3 4B Instruct MLX 4-bit when installed (Models → Planning (motion / packs), ~2.3 GB, Apache-2.0), with a deterministic character-aware rule fallback otherwise. Custom instructions never invent equipment unless the instruction names it. Planned custom actions draw 3–4 reference-guided key poses from the selected sprite (reference attention to the source, palette locked), assemble them locally and insert 1–2 in-between frames between different key poses (deterministic bbox-morph fallback, plus an optional small locally trained model under `~/.pixtorm/models/inbetween/`; palette-locked and aligned to the base baseline); `hurt` is a deterministic pixel transform. Everything runs offline on local weights. Only `expression` remains experimental (full-body faces are only a few pixels at 32×32). Automatic planner-derived suggestion chips and the CopyAnim pilot are not part of the UI.
- **Result preview**: frame stepping, play/pause, onion skin; Accept/Reject inline in Step 03 (no separate export step).
- **Library**: actions grouped by object; preview, rename display name, open folder, clear object/action; any existing object can start a new motion that merges into the same object.
- **Models**: Solstice 62M (default, Apache-2.0) and optional Sprite Canvas v3 (`pixelsprite-canvas-v3`, CC BY-NC 4.0); selective on-demand download, activation, deletion, and dependency cleanup.
- **Desktop UX**: persistent tabs preserve Create state; `⌘1/2/3` switches views; `⌘/Ctrl + Enter` triggers Generate / Generate motion.

## Quickstart

Requirements: macOS, Node.js + pnpm, Rust, Python 3 with the packages in [`engine/requirements.txt`](./engine/requirements.txt). The workers auto-detect a repo-root `.venv-sprite` interpreter, then `~/.pixtorm/.venv-sprite/bin/python`, then `$HOME/ComfyUI/.venv/bin/python`, then `python3` (or set `PIXTORM_*_PYTHON`).

```bash
# 0) Python sidecar environment (repo root)
python3 -m venv .venv-sprite
.venv-sprite/bin/pip install -r engine/requirements.txt

# 1) Build the Rust worker
cd engine && cargo build --release

# 2) Run the desktop app
cd ../app && pnpm install && pnpm tauri dev
```

On first run, open **Models** and download **Solstice 62M** (~520 MB; teacher / student-20-step + Prism 60M text encoder). The optional `Sprite Canvas v3` model is ~875 MB and additionally needs the MiniLM text encoder.

### Environment Variables

All path/interpreter variables use the `PIXTORM_` prefix:

- `PIXTORM_HOME`: data root, defaults to `~/.pixtorm` (a legacy `~/.pixelcraft` directory is migrated automatically on first start)
- `PIXTORM_ENGINE_BIN`: override the `pixtorm-engine` executable path
- `PIXTORM_SPRITE_PYTHON` / `PIXTORM_SOLSTICE_PYTHON`: sidecar Python interpreters
- `PIXTORM_SPRITE_DEVICE` / `PIXTORM_SOLSTICE_DEVICE`: device override (`mps`, `cpu`, etc.)
- `PIXTORM_HF_ENDPOINT` / `PIXTORM_HF_ENDPOINTS`: model download endpoint overrides

## Storage Layout

```text
~/.pixtorm/
├── models/                      # on-demand models and active.json
├── assets/objects/<object>/     # source.png, object.json (+ packId/packName/packType), actions/<action>/{strip.png,sheet.json,preview.gif}
├── assets/packs/<pack>/         # pack.json (id/name/description/world/timestamps)
└── cache/                       # candidate sprites and render intermediates
```

## Verification

```bash
cd app && pnpm check && pnpm build
cd app/src-tauri && cargo test
cd engine && cargo build --release && cargo test
python3 -m py_compile engine/py/*.py engine/py/vendor/solstice_nodes/pixelart/*.py
python -m unittest discover -s engine/py -p 'test_*.py'
```

Real-model end-to-end test (requires Solstice models in `~/.pixtorm/models`):

```bash
cd app/src-tauri && cargo test --lib engine::worker::tests::real_solstice_end_to_end -- --ignored
```

## Contributing & Security

Issues and pull requests are welcome. See [`CONTRIBUTING.md`](./CONTRIBUTING.md), [`CODE_OF_CONDUCT.md`](./CODE_OF_CONDUCT.md), and [`AGENTS.md`](./AGENTS.md) for development and coding-agent guidance. Please report vulnerabilities privately according to [`SECURITY.md`](./SECURITY.md).

## Releases

Pushing a `v*` tag triggers [`.github/workflows/release.yml`](./.github/workflows/release.yml), which builds `pixtorm-engine`, bundles it with the Python sidecars into the macOS Tauri app, verifies the app bundle signature and resources, and creates a **draft GitHub Release** with `.dmg`, `.app.zip`, and `SHA256SUMS.txt`. The build is **ad-hoc signed and not notarized**. On macOS 15/26, the Gatekeeper alert has no in-dialog bypass: drag the app to Applications, try to open it once, then go to **System Settings → Privacy & Security → Open Anyway** (available for about an hour after the attempt), or run `xattr -dr com.apple.quarantine /Applications/Pixtorm.app`. A fully warning-free build requires an Apple Developer ID certificate and notarization. The packaged app still needs a local Python environment (`~/.pixtorm/.venv-sprite`, `$HOME/ComfyUI/.venv`, or `PIXTORM_*_PYTHON`); model weights are never included in releases.

## License

Pixtorm source code is licensed under the **MIT License** — see [`LICENSE`](./LICENSE). Third-party components, vendored code, and runtime-downloaded models follow their own licenses — see [`THIRD_PARTY_NOTICES.md`](./THIRD_PARTY_NOTICES.md).

## Known Limitations

- Packs are static-only for now (no motion generated inside the Packs flow; saved pack assets can generate motion later from Library). Pack planning uses the same optional local Qwen3 4B planner model as motion planning (fallback: deterministic themed rules with 15 assets); planning takes ~20s cold on M1 Pro. Solstice pack generation batches 2 assets (8 candidate rows) per forward by default; measured on M1 Pro 32GB: 14 assets × 4 candidates took ~34.9s cold / ~27.4s warm versus ~57.3s sequential (`sprite.generate` ×14), ~1.6–2.1× faster. Batch sizes 4/8/16 measured 32.3/28.5/27.0s warm. Prompt quality varies and a few assets (effects/terrain) can be abstract at 32×32. Sprite Canvas v3 pack fallback is sequential inside one engine call. Per-asset generation/refinement has no cancel (sidecar calls are synchronous).
- Motion rendering is local Solstice-only; character custom instructions are planned on demand by the local planner (Qwen3 4B MLX when installed, rule fallback otherwise); automatic suggestion chips were removed because their quality was not acceptable. No VFX emitters. Planning takes ~5–15 s on M1 Pro; without the planner model custom instructions use deterministic rules. In-betweening is gated in `auto` mode: transitions with a large pixel change are kept as clean key-pose cuts (no ghosting), so large pose changes may show no inserted frames; the optional neural in-between model is trained locally and only helps smooth/small transitions. Pose quality varies with the sprite seed; `expression` is experimental because full-body faces are only 4–6 px at 32×32.
- The planner model needs `mlx-lm` on macOS arm64 (`engine/requirements.txt`); if `mlx-lm` or the planner weights are missing, custom motion instructions fall back to rules and basic actions still work.
- Custom/planned actions are character-only; they are stored as custom actions using the planner's label. Legacy fixed recipes (`run`/`jump`/`emote`/`slash`/`cast`/`shoot`/`block`) remain in the engine for saved actions but are no longer shown as a global character menu.
- `jump` on full-height 32×32 sprites has limited canvas headroom; air poses tuck the legs and lift at most 3 px to avoid clipping.
- Turnaround/expression sheets and the reference-guided pose actions do not expose mask/pivot controls in the UI; pose words are derived from the action (and the prompt's weapon word for `slash`).
- The desktop app primarily targets macOS / MPS; other platforms need a working local Python inference environment.
- Code and model licenses differ: Solstice 62M is Apache-2.0, Prism is under Gemma Terms, Pixel Art Nodes and `pixelsprite` code are Apache-2.0, and Sprite Canvas v3 weights are CC BY-NC 4.0 (non-commercial). See `RESEARCH.md` and the LICENSE/NOTICE files in `engine/py/vendor/`.
