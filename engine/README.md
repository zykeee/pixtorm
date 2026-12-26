# pixtorm-engine (Pixtorm Rust Worker)

**Local-first pixel art studio. Fully offline.**

Local-only Rust stdio worker for Pixtorm. Speaks line-delimited JSON-RPC 2.0 on stdin/stdout and lazily spawns persistent Python model sidecars.

## Methods

Actively used by the Pixtorm UI:

- `engine.status` — worker metadata and Solstice model availability.
- `sprite.generate` — routes by `models/active.json`:
  - active `solstice-62m-pixel-art` → `engine/py/solstice_sidecar.py` (Solstice student 20-step + Prism 60M)
  - active `pixelsprite-canvas-v3` → `engine/py/sprite_sidecar.py` (Sprite Canvas v3 + MiniLM)
- `solstice.animate` — Solstice 62M teacher (30-step Heun) + Prism + vendored Pixel Art Nodes:
  - `motion`: `walk` / `hop` / `idle` / `static`
  - params: `sprite_path|sprite_id`, `prompt`, `category`, `view`, `frames`, `facing`, `method` (`shear|redraw`), `kind` (`auto|biped|quadruped`), `idle_mode` (`auto|body|float|flame|liquid|sway`), `seed`, `out_dir`
  - writes `frame_XX.png` (32px), `strip.png` (192px frames, 4px gap), `preview.gif` (192px transparent, 120ms/frame); returns frame_count / frame_ms / duration_ms / info / mode / timing_ms
- `job.cancel` — synchronous worker, returns `false` (model calls are not interruptible).

Progress is streamed via sidecar notifications (`{"notify":{"stage":...,"percent":0..100,"message":...}}`), including per-step updates during leg-redraw animation.

## Sidecars

Python runtime packages are listed in `engine/requirements.txt` (`torch`, `numpy`, `Pillow`, `scipy`, `safetensors`, `huggingface_hub`, `transformers`). Create a repo-root `.venv-sprite` and install them to get automatic sidecar discovery.

| Kind | Script | Interpreter discovery |
|---|---|---|
| `Sprite` | `engine/py/sprite_sidecar.py` | `PIXTORM_SPRITE_PYTHON` → `.venv-sprite/bin/python` → `$HOME/ComfyUI/.venv/bin/python` → `python3` |
| `Solstice` | `engine/py/solstice_sidecar.py` | `PIXTORM_SOLSTICE_PYTHON` → same fallbacks |

Vendored Python packages (Apache-2.0) live in `engine/py/vendor/`:

- `pixelsprite/` — sprite generation package (model weights are CC BY-NC 4.0, downloaded separately).
- `solstice_nodes/pixelart/` — core of ComfyUI Pixel Art Nodes with `configs/`, LICENSE and NOTICE. No ComfyUI runtime is required by the standalone sidecar.
  - Local bug fix in `pixelart/walk.py::rescale`: clamp `bottom` to canvas height and `top = max(0, bottom - nh)` so `hop` does not crash when a sprite bbox does not touch the bottom row.

Model locations (override root with `PIXTORM_HOME`):

```text
~/.pixtorm/models/
├── active.json                                   # {"sprite":"solstice-62m-pixel-art"}
├── sprite/solstice-62m-pixel-art/
│   └── pytorch/d62-1211/bf16/{teacher,student-20-step}.safetensors
├── sprite/pixelsprite-canvas-v3/                 # config/model/palette
└── text/
    ├── solstice-prism-60m/                       # config/model/tokenizer (Gemma Terms)
    └── minilm-l12-v2/                            # MiniLM for Sprite Canvas v3
```

Downloads are managed by `app/src-tauri/src/models.rs` through `engine/py/model_manager.py`: probes `huggingface.co` then `hf-mirror.com` (override `PIXTORM_HF_ENDPOINT` / `PIXTORM_HF_ENDPOINTS`), streams JSON progress, and supports `allow_patterns`.

## Protocol

Line-delimited JSON-RPC 2.0. Requests use `sprite_path` or `sprite_id` (resolved to `~/.pixtorm/cache/sprites/<id>.png`) and optional `job_id`. Notifications match `EngineEvent` in `app/src-tauri/src/engine/protocol.rs`:

```json
{"jsonrpc":"2.0","method":"job.progress","params":{"event":"job.progress","job_id":"...","stage":"Generating motion","percent":50}}
```

followed by `job.done` or `job.error` and the matching response `{"jsonrpc":"2.0","id":N,"result":...}`.

```bash
printf '%s\n' \
  '{"jsonrpc":"2.0","id":1,"method":"engine.status","params":{}}' \
  '{"jsonrpc":"2.0","id":2,"method":"sprite.generate","params":{"prompt":"a knight in red armor, side view","n":2,"seed":55,"category":"character","view":"side","job_id":"g1"}}' \
  '{"jsonrpc":"2.0","id":3,"method":"solstice.animate","params":{"sprite_id":"<id>","prompt":"a knight in red armor, side view","category":"character","view":"side","motion":"walk","frames":4,"job_id":"a1"}}' \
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
