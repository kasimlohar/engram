---
type: Decision
title: "Adopt a Tier 2 local hybrid index over the Markdown graph"
status: stable
generated:
  by: claude-code
  at: 2026-12-09T05:56:00Z
verified:
  - by: human:kasimlohar
    at: 2026-12-09T16:35:00Z
trust_tier: trusted
tenant: default
acl:
  - engram-reader
  - engram-editor
  - engram-admin
valid_from: 2026-12-09T12:09:30Z
stale_after: 2027-06-09
sources:
  - id: brief
    resource: /_sources/2026-12-09-tier-2-hybrid-retrieval.md
    sha256: 00f4569cafaa6b7e59f4953717d6e040d5a1e72d9ee6f17ac4514388bc520ca6
depends_on:
  - /wiki/decisions/0002-validator-gate.md
supersedes:
  - target: /wiki/decisions/0001-tier-1-markdown-graph.md
    valid_from: 2026-12-09T12:09:30Z
related:
  - /wiki/mocs/memory-design.md
  - /wiki/mocs/provenance-and-validation.md
  - /wiki/mocs/retrieval-and-qmd.md
  - /wiki/concepts/token-economics.md
---
# Adopt a Tier 2 local hybrid index over the Markdown graph

## Context

Tier 1 navigation is fast when the agent already knows the term, filename, or
graph path. It is weak when a question is paraphrased and the agent does not
know which exact words the bundle uses. Adding a local hybrid index improves
recall without making the index authoritative.[^brief]

The upgrade also needs to preserve the original guarantees: Git-tracked
Markdown remains the only durable knowledge store, every claim keeps its
source hash, and the deterministic validator still gates canonical writes.[^brief]

## Decision

Keep the Markdown bundle as the sole source of truth and add four disposable
retrieval layers:

1. **Local hybrid index.** `qmd` indexes `engram/` with path-scoped context for
   `wiki/`, `research/`, and `_sources/`. Its SQLite database and model cache
   stay outside Git.[^brief]
2. **Automated refresh.** A Git `post-commit` hook calls
   `scripts/reindex.sh`, which runs `qmd update` and `qmd embed -c engram` only
   after commits touching the bundle.[^brief]
3. **Domain Maps of Content.** `wiki/mocs/` provides short entry points for
   memory design, provenance and validation, and retrieval. There is no global
   `index.md` duplicating the graph.[^brief]
4. **Four retrieval routes.** Exact terms use `grep`/`glob` or `qmd search`;
   paraphrased recall uses `qmd query`; weak semantic results must fall back to
   exact search; relationship questions follow typed edges and bundle links.
   The full contract lives in [AGENTS.md](/AGENTS.md).[^brief]

The validator now also reports orphan wiki pages, candidate duplicate nodes,
and unresolved `> CONFLICT:` callouts.[^brief]

## Consequences

- **Positive:** paraphrased recall improves without changing which files are
  canonical.
- **Positive:** the index is disposable; deleting it loses no knowledge and
  cannot corrupt provenance.
- **Positive:** reindexing is local-only and needs no hosted service or API key.
- **Negative:** `qmd` and its local models add a tool dependency and disk use.
- **Negative:** the index can lag a working-tree edit; Markdown navigation and
  the validator must remain the fallback.
- **Guardrail:** rerankers can demote exact matches, so a weak `qmd query` must
  be followed by `qmd search` or `grep` before declaring a topic absent.[^brief]

## Ruled out

- **Committing the SQLite index.** It is derived state, drifts from Markdown,
  and would make diffs and clones carry an opaque binary.[^brief]
- **Making the vector store authoritative.** Retrieval similarity does not
  prove source provenance or schema conformance; the validator and hashes
  remain the authority.[^brief]
- **A single global `index.md`.** It would duplicate navigation and rot; short
  domain MOCs stay closer to their hub nodes.[^brief]

[^brief]: [Tier 2 hybrid retrieval upgrade brief](/_sources/2026-12-09-tier-2-hybrid-retrieval.md)
