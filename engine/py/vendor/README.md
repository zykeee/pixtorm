# Vendored Python package

`pixelsprite/` is copied from https://github.com/ihor-umanets/pixelsprite (package version 0.1.0, Apache-2.0)
so the sprite sidecar can import it offline. The `pixelsprite-canvas-v3` model weights are **not** vendored and
are distributed under CC BY-NC 4.0 (research/non-commercial use only).

## solstice_nodes (ComfyUI Pixel Art Nodes core)

`solstice_nodes/` is synced from https://github.com/thalismind/comfyui-pixel-art-nodes at commit
`7a409b68acd6f99282afbc17b6e1037c22201251` (`v0.4.0-48-g7a409b6`, 2026-12-26), Apache-2.0.
It vendors the standalone core consumed by the offline Solstice sidecar: `backend.py`, `catalog.json`,
`configs/`, `edit.py`, `equip.py`, `expressions.py`, `flare.py`, `idle.py`, `itemset.py`, `nyx.py`,
`palette.py`, `prism.py`, `sampling.py`, `solstice.py`, `turnaround.py`, `walk.py`, plus the upstream
`LICENSE` and `NOTICE` files. No ComfyUI runtime is required.

Local patches on top of that commit (upstream at this commit does not include them):

- `pixelart/walk.py::rescale`: clamp the vertical slice (`bottom = min(canvas_h, max(nh, y1 + 1 - up)); top = max(0, bottom - nh)`) so hop stretching cannot create negative-height slices when a sprite bbox does not touch the canvas bottom.
- `pixelart/walk.py::walk(..., progress=None)`: optional per-step progress callback wired to the vendored redraw `equip.inpaint` callback so the sidecar can stream leg-redraw progress.

Keep the upstream `LICENSE`/`NOTICE` intact when updating the vendor snapshot.
