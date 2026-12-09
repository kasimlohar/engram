# engram Log

Append-only. New entries go at the bottom; never edit or reorder prior entries.

## 2026-12-09T10:41:33Z — bootstrap

- Created the Tier 1 bundle: `_sources/`, `research/`, `wiki/concepts/`,
  `wiki/entities/`, `wiki/decisions/`, `_archive/`, and `scripts/`.
- Added [AGENTS.md](/AGENTS.md) with the ingest, consolidation, and rule-hygiene
  contract.

## 2026-12-09T10:41:33Z — ingest

- Preserved the full research input verbatim as
  [2026-12-09-agent-markdown-kg-research.md](/_sources/2026-12-09-agent-markdown-kg-research.md),
  copied byte-for-byte from `docs/research.md`.
- SHA-256: `0bb52441c57d08a711da3bc217f910e84461efbb9c3cc7710c5a6fb09329357a`.

## 2026-12-09T10:41:33Z — canonicalize

- Created the sample decision at
  [/wiki/decisions/0001-tier-1-markdown-graph.md](/wiki/decisions/0001-tier-1-markdown-graph.md)
  (`status: stable`). It cites the preserved research snapshot via the
  `research` source id.

## 2026-12-09T10:42:35Z — audit

- Ran `python engram/scripts/validate.py`: **PASS** — 1 node, 3 link
  documents, 4 bundle links, 1 source reference, 0 errors, 0 warnings.

## 2026-12-09T11:00:13Z — seed

- Created five canonical nodes from the preserved research snapshot:
  - [/wiki/concepts/compilation-first-memory.md](/wiki/concepts/compilation-first-memory.md)
  - [/wiki/concepts/source-hash-provenance.md](/wiki/concepts/source-hash-provenance.md)
  - [/wiki/concepts/token-economics.md](/wiki/concepts/token-economics.md)
  - [/wiki/entities/open-knowledge-format.md](/wiki/entities/open-knowledge-format.md)
  - [/wiki/decisions/0002-validator-gate.md](/wiki/decisions/0002-validator-gate.md)
- Added typed `related` / `depends_on` edges linking the new nodes to
  [/wiki/decisions/0001-tier-1-markdown-graph.md](/wiki/decisions/0001-tier-1-markdown-graph.md).
- Initialized `engram/` as its own Git repository on `main` and added
  `.gitattributes` (byte-exact `_sources/`) plus `.gitignore` (editor and OS
  cruft).

## 2026-12-09T11:00:19Z — audit

- Ran `python engram/scripts/validate.py`: **PASS** — 6 nodes, 8 link
  documents, 16 bundle links, 6 source references, 0 errors, 0 warnings.
- Checked typed edges manually: all `related` and `depends_on` targets resolve.

## 2026-12-09T11:13:10Z — validator

- Extended `scripts/validate.py` to resolve typed-edge targets for
  `depends_on`, `supersedes`, `contradicts`, and `related`. Dangling,
  non-bundle-relative, and non-file targets fail; duplicate and non-Markdown
  targets warn.
- The run summary now reports a typed-edge count.
- Updated [/wiki/decisions/0002-validator-gate.md](/wiki/decisions/0002-validator-gate.md)
  and [AGENTS.md](/AGENTS.md) to reflect the expanded gate.

## 2026-12-09T11:13:18Z — audit

- Ran `python engram/scripts/validate.py`: **PASS** — 6 nodes, 8 link
  documents, 18 bundle links, 16 typed edges, 6 source references, 0 errors,
  0 warnings.
- Negative test: a missing `related` target and a non-bundle `depends_on`
  target both failed as expected.
