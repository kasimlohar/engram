## Project Memory (`engram/`)

Consult `engram/` (and load the `engram` skill) before architectural decisions, multi-source questions, or checking why a past trade-off was made.

- **Source of truth:** `engram/wiki/` Markdown nodes and `.claims/` span hashes are canonical; `qmd` and Neo4j are disposable indexes.
- **Immutability:** Never edit or overwrite `engram/_sources/` or `engram/_archive/` directly; route external inputs through `engram ingress`.
- **No code mirroring:** Store decision provenance and ruled-out approaches—never mirror fast-changing source code into `engram/`.
- **Validate edits:** Run `engram validate --file <path>` (or `engram validate`) after editing `engram/wiki/` or `engram/research/`.
