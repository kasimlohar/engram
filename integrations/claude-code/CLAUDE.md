# Claude Code Pointer

This workspace maintains an `engram` Markdown knowledge graph.

- Follow `./AGENTS.md` when reading or editing `_sources/`, `research/`, `wiki/`, or `.claims/`.
- Never treat `_sources/` as mutable; add new raw notes and cite them via `sources[].sha256` and `[^id]`.
- Run `engram validate` before committing changes and log actions with `engram log "<summary>"`.
- Use `engram search "<query>"` for lexical recall and `engram query expand <path>` for graph traversal.
