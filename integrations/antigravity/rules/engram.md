---
trigger: glob
globs: "engram/**/*.md"
description: "Enforce OKF v0.2 frontmatter, bundle-relative links, SHA-256 provenance, and immutability invariants in engram/."
---

# engram Graph Invariants

- **Canonical source of truth:** Git-tracked Markdown in `engram/wiki/` and `engram/research/` is canonical; `qmd` and Neo4j are disposable indexes.
- **Immutability:** Never edit or overwrite `engram/_sources/` or `engram/_archive/`. Route external inputs through `engram ingress`.
- **OKF v0.2 frontmatter:** Every node requires `type`, `title`, `status`, `generated`, `stale_after`, `sources`, `trust_tier`, `tenant`, and `acl`.
- **Citations & links:** Cite material claims inline with `[^id]` footnotes matching `sources[].sha256`, use bundle-relative `/wiki/...` links (never wikilinks), and never mark a node `verified` if its `.claims/` sidecar has span-hash drift.
- **Conflicts & validation:** Flag contradictions explicitly with `> CONFLICT:` callouts and validate edits via `engram validate --file <path>`.
