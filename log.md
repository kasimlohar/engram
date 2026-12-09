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

## 2026-12-09T12:08:43Z — ingest

- Preserved the Tier 2 upgrade brief verbatim as
  [2026-12-09-tier-2-hybrid-retrieval.md](/_sources/2026-12-09-tier-2-hybrid-retrieval.md).
- SHA-256: `00f4569cafaa6b7e59f4953717d6e040d5a1e72d9ee6f17ac4514388bc520ca6`.

## 2026-12-09T12:09:30Z — canonicalize

- Added [/wiki/decisions/0003-tier-2-hybrid-retrieval.md](/wiki/decisions/0003-tier-2-hybrid-retrieval.md),
  which supersedes the Tier 1 retrieval decision while keeping Markdown canonical.
- Added domain MOCs at
  [/wiki/mocs/memory-design.md](/wiki/mocs/memory-design.md),
  [/wiki/mocs/provenance-and-validation.md](/wiki/mocs/provenance-and-validation.md),
  and [/wiki/mocs/retrieval-and-qmd.md](/wiki/mocs/retrieval-and-qmd.md).
- Marked [/wiki/decisions/0001-tier-1-markdown-graph.md](/wiki/decisions/0001-tier-1-markdown-graph.md)
  `deprecated` and extended
  [/wiki/decisions/0002-validator-gate.md](/wiki/decisions/0002-validator-gate.md)
  with the new hygiene checks.

## 2026-12-09T12:10:15Z — validator

- Extended `scripts/validate.py` to report orphan wiki pages, normalized
  filename/title/alias duplicate candidates, and unresolved `> CONFLICT:`
  callouts. Hygiene findings are warnings; schema, link, edge, hash, and
  staleness failures still fail the run.
- Added `wiki/mocs`, `scripts/reindex.sh`, and the tracked hook to the required
  structure. Temporary negative fixture produced 2 orphans, 1 duplicate group,
  and 1 open conflict as expected.

## 2026-12-09T12:11:00Z — tier 2

- Installed `qmd` 2.9.0, added the `engram` collection with context labels for
  `wiki/`, `research/`, and `_sources/`, and embedded 81 chunks from 14
  Markdown files.
- Added `scripts/reindex.sh`, a versioned `scripts/git-hooks/post-commit`
  (enabled with `core.hooksPath`), and `.mcp.json` for the local HTTP MCP
  endpoint.
- Added SQLite, `.qmd/`, cache, and `node_modules/` ignore rules.

## 2026-12-09T12:12:00Z — audit

- Ran `python scripts/validate.py`: **PASS** — 10 nodes, 12 link documents,
  42 bundle links, 29 typed edges, 11 source references, 0 orphans,
  0 duplicate groups, 0 open conflicts, 0 errors, 0 warnings.
- Ran `qmd search "21.2x" -c engram`: top hit
  `qmd://engram/wiki/concepts/token-economics.md`.
- Ran a structured paraphrased `qmd query` with `lex` + `vec`: top hits were
  the validator decision, the Tier 1 decision, and source-hash provenance.
  `--no-rerank` was used; the expansion/rerank model download did not finish on
  this host.
- Verified `http://127.0.0.1:8181/health` returns `ok` and `git status` shows no
  SQLite or cache files.
