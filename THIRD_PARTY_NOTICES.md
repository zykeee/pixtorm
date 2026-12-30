# Third-Party Notices

Pixtorm source code is licensed under the MIT License (see `LICENSE`). Third-party components and models remain under their own licenses.

## Vendored code

| Component | Location | License | Notes |
|---|---|---|---|
| ComfyUI Pixel Art Nodes (`solstice_nodes/pixelart`) | `engine/py/vendor/solstice_nodes/` | Apache-2.0 | Synced from `thalismind/comfyui-pixel-art-nodes` `v0.4.0-48-g7a409b6` (`7a409b68`, 2026-12-26); see `engine/py/vendor/solstice_nodes/LICENSE` and `NOTICE` |
| `pixelsprite` Python package | `engine/py/vendor/pixelsprite/` | Apache-2.0 | Code copied from `ihor-umanets/pixelsprite`; see `engine/py/vendor/pixelsprite/LICENSE` |
| `pixelsprite-canvas-v3` model weights | Not bundled; downloaded at runtime via Models | CC BY-NC 4.0 | Non-commercial / research use only |

## Models downloaded at runtime

Pixtorm does not redistribute model weights. Users download them from the source repositories and must follow their respective licenses:

| Model | Source | License |
|---|---|---|
| Solstice 62M (`solstice-62m-pixel-art`) | `ThalisAI/solstice-62m-pixel-art` | Apache-2.0 |
| Solstice Prism 60M (`solstice-prism-60m-t5gemma2b`) | `ThalisAI/solstice-prism-60m-t5gemma2b` | Gemma Model Derivatives (Gemma Terms) |
| MiniLM-L12-v2 | `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2` | Apache-2.0 |
| Sprite Canvas v3 (`pixelsprite-canvas-v3`) | `ihor-umanets/pixelsprite-canvas-v3` | CC BY-NC 4.0 (non-commercial) |
| Qwen3 4B Instruct 2507 MLX 4-bit (optional motion planner) | `mlx-community/Qwen3-4B-Instruct-2507-4bit` | Apache-2.0 |

## Runtime dependencies

Frontend, desktop shell, and Python dependencies (Tauri, Svelte, Vite, PyTorch, transformers, huggingface_hub, mlx-lm, Pillow, NumPy, etc.) are installed via their package managers and remain under their own licenses.

## Trademarks

The Pixtorm name and logo are not licensed for use in a way that suggests endorsement or affiliation without permission.
