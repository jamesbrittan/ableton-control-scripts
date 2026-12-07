# Agent guide

Ableton Live 12 Remote Scripts (Python) for a Faderfox MX12 and an OXI E16, plus a companion E16 Lua script. See `README.md` for what they do.

- **Coding standards:** follow [`CODING_STANDARDS.md`](CODING_STANDARDS.md) when writing or reviewing code. A review reports its Standards and Spec findings separately.
- **Glossary:** take every name from [`CONTEXT.md`](CONTEXT.md) when naming code or writing docs.
- **Task specs:** [`todo.md`](todo.md) holds them, and each task is mirrored as a GitHub issue. That issue is the spec a PR is reviewed against.
- **Decisions:** read [`docs/adr/`](docs/adr/) before changing behaviour that an ADR covers.
- **Tests:** `python3 -m unittest discover tests`, run from the repo root.
