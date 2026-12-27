# Pixtorm

**Local-first pixel art studio. Fully offline.**

English | [简体中文](./README.zh-CN.md)

<p align="center">
  <img src="./docs/screenshots/create.png" alt="Pixtorm Create view" width="49%" />
  <img src="./docs/screenshots/library.png" alt="Pixtorm Library view" width="49%" />
</p>

**Pixtorm** is a local-first pixel sprite and motion workbench: describe an object, generate 32×32 sprites, animate them with walk / hop / idle / static motion, and manage assets in a local Library. Everything runs on your machine; models are downloaded on demand and nothing is uploaded.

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
- **Random prompt**: 50 built-in preset prompts grouped by object type (no model call).
- **Motion**: Solstice 62M + Prism 60M + Pixel Art Nodes; supports `walk` / `hop` / `idle` / `static`; advanced options for frames, facing, body kind (biped/quadruped), method (shear/redraw/), and idle sub-mode.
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
├── assets/objects/<object>/     # source.png, object.json, actions/<action>/{strip.png,sheet.json,preview.gif}
└── cache/                       # candidate sprites and render intermediates
```

## Verification

```bash
cd app && pnpm check && pnpm build
cd app/src-tauri && cargo test
cd engine && cargo build --release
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

- Motion is limited to Solstice `walk` / `hop` / `idle` / `static`; no `slash` / `cast` / `dodge` / `jump` or VFX.
- The desktop app primarily targets macOS / MPS; other platforms need a working local Python inference environment.
- Code and model licenses differ: Solstice 62M is Apache-2.0, Prism is under Gemma Terms, Pixel Art Nodes and `pixelsprite` code are Apache-2.0, and Sprite Canvas v3 weights are CC BY-NC 4.0 (non-commercial). See `RESEARCH.md` and the LICENSE/NOTICE files in `engine/py/vendor/`.
