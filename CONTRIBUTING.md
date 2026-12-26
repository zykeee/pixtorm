# Contributing to Pixtorm

Thanks for your interest in improving Pixtorm! Please read [`AGENTS.md`](./AGENTS.md) and [`ARCHITECTURE.md`](./ARCHITECTURE.md) before making substantial changes.

## Development setup

```bash
# Python sidecar env (repo root)
python3 -m venv .venv-sprite
.venv-sprite/bin/pip install -r engine/requirements.txt

# Rust engine worker
cd engine && cargo build --release

# Desktop app
cd ../app && pnpm install && pnpm tauri dev
```

## Before opening a PR

Run the relevant checks:

```bash
cd app && pnpm check && pnpm build
cd app/src-tauri && cargo test
cd engine && cargo build --release && cargo test
python3 -m py_compile engine/py/*.py
```

Real-model tests are ignored by default and need local Solstice models:

```bash
cd app/src-tauri && cargo test --lib engine::worker::tests::real_solstice_end_to_end -- --ignored
```

## Guidelines

- Keep changes focused; avoid unrelated refactors in feature PRs.
- English is the default language for code, comments, docs, protocol/status/error strings, and UI copy. Chinese is only allowed in the localized `zh` dictionary in `app/src/lib/i18n.svelte.ts` and `*.zh-CN.md` docs.
- Keep the architecture boundaries intact: all inference is local; model weights are downloaded at runtime and never committed.
- Do not commit `target/`, `node_modules/`, `dist/`, model files, caches, local paths, or secrets.
- Do not reintroduce removed experiments or legacy Rig/Planner code. See `RESEARCH.md` for context.
- Preserve third-party licenses in `engine/py/vendor/` and keep `THIRD_PARTY_NOTICES.md` accurate.
- UI changes: keep English and Chinese strings in sync; use “motion” wording in English (not “animation”).
- Add or update tests when changing storage, model catalog, or protocol behavior.

## Reporting issues

Use the GitHub issue templates. For security issues, follow [`SECURITY.md`](./SECURITY.md) instead of opening a public issue.

By contributing, you agree that your contributions are licensed under the MIT License.
