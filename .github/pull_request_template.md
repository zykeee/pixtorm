## Summary

<!-- What changed and why? Link related issues. -->

## Testing

<!-- Commands run and/or screenshots/GIFs for UI changes. -->

- [ ] `cd app && pnpm check && pnpm build`
- [ ] `cd app/src-tauri && cargo test`
- [ ] `cd engine && cargo build --release && cargo test` (if engine touched)
- [ ] Python `py_compile` (if sidecars touched)
- [ ] Real-model check when relevant (`real_solstice_end_to_end`)

## Checklist

- [ ] English is the default for code/comments/docs/protocol strings; Chinese only in localized UI/docs
- [ ] No model weights, `target/`, `node_modules/`, `dist/`, caches, personal paths, or secrets included
- [ ] Vendor licenses and `THIRD_PARTY_NOTICES.md` remain accurate
- [ ] Docs updated if behavior/architecture changed
