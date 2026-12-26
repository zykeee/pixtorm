# Security Policy

Pixtorm is a local-first desktop app. It does not run a server, does not upload user data, and only accesses the network when the user downloads models.

## Supported versions

| Version | Supported |
|---|---|
| main (development) | Yes |
| Latest tagged release | Yes, if present |
| Older releases | Best effort |

## Reporting a vulnerability

Please **do not** report security issues in public GitHub issues.

Use GitHub's private vulnerability reporting for this repository (Security → Advisories → Report a vulnerability). Include:

- a description of the issue and its impact,
- steps to reproduce,
- affected version/commit,
- any relevant logs (redact tokens, personal paths, and private data).

We will acknowledge reports as soon as possible and coordinate a fix and disclosure timeline.

## Scope notes

- The app spawns a local Rust worker (`pixtorm-engine`) and Python sidecars from the repository checkout; keep your local environment and model sources trusted.
- Model weights are downloaded from Hugging Face / mirrors and run locally. Only install models from the official sources listed in the Models page.
- Storage paths are validated by the Rust backend under `~/.pixtorm/`; report any path traversal or unintended file access as a security issue.
