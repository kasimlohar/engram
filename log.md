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

## 2026-12-09T16:15:00Z — ingest

- Preserved the Tier 3 upgrade brief verbatim as
  [2026-12-09-tier-3-graph-temporal.md](/_sources/2026-12-09-tier-3-graph-temporal.md).
- SHA-256: `9a7c88a445c94bea0c62ce5e318473615b88ba1ba99650201057cec00475ac94`.

## 2026-12-09T16:22:00Z — canonicalize

- Added [/wiki/decisions/0004-tier-3-graph-temporal.md](/wiki/decisions/0004-tier-3-graph-temporal.md)
  (`status: stable`), extending Tier 2 with a disposable Neo4j graph projection,
  bi-temporal tracking, `.claims/` source-span verification, entity resolution,
  and worktree-isolated consolidation.
- Added bi-temporal `valid_from` / `valid_to` metadata to
  [/wiki/decisions/0001-tier-1-markdown-graph.md](/wiki/decisions/0001-tier-1-markdown-graph.md)
  and [/wiki/decisions/0003-tier-2-hybrid-retrieval.md](/wiki/decisions/0003-tier-2-hybrid-retrieval.md),
  and linked the new decision in
  [/wiki/mocs/retrieval-and-qmd.md](/wiki/mocs/retrieval-and-qmd.md) and
  [/wiki/mocs/provenance-and-validation.md](/wiki/mocs/provenance-and-validation.md).
- Created 11 `.claims/` JSON sidecar files (one per canonical `wiki/` page)
  covering 24 claims with exact source line spans and SHA-256 hashes.

## 2026-12-09T16:24:00Z — tier 3 & validator

- Added `docker-compose.yml` (`neo4j:5-community`, `.neo4j/` gitignored),
  `scripts/neo4j_client.py`, `scripts/sync_graph.py`, `scripts/graph_query.py`
  (`expand`, `path`, `as-of`, `analytics`), `scripts/graph_mcp.py`,
  `scripts/resolve.py`, and `scripts/consolidate.sh`, plus `.worktrees/`
  ignore rules.
- Extended `scripts/validate.py` for `valid_from`/`valid_to` on nodes and
  typed edges (`same_as`, `different_from` included) and deterministic `.claims/`
  span-hash + `CLAIMS DISCIPLINE` gating.
- Updated `scripts/reindex.sh` to run `sync_graph.py` alongside `qmd` and
  updated [AGENTS.md](/AGENTS.md) (85 lines) with Route 5, claims discipline,
  and worktree concurrency rules.

## 2026-12-09T16:27:00Z — audit

- Ran `scripts/validate.py`: **PASS** — 11 nodes, 13 link documents, 53 bundle
  links, 34 typed edges, 13 source references, 11 `.claims/` sidecars (24
  claims, 0 stale), 0 orphans, 0 duplicate groups, 0 open conflicts, 0 errors,
  0 warnings.
- Ran `scripts/reindex.sh`: `qmd` updated and embedded chunks; `sync_graph.py`
  projected 11 `Document`, 40 `Section`, 3 `Source` nodes, and 122 relationships
  into Neo4j (incremental re-run showed `synced=0, unchanged=11`).
- Verified `scripts/graph_query.py` (`expand`, `path`, `as-of` at
  `2026-12-09T11:00:00Z` [ACTIVE] vs `2026-12-09T13:00:00Z` [INACTIVE/EXPIRED],
  and `analytics`) plus `scripts/graph_mcp.py` read-only JSON-RPC.
- Negative/isolation checks: simulated `_sources/` span edit + `verified`
  triggered `STALE` and `CLAIMS DISCIPLINE` errors (exit 1); `resolve.py`
  scored High/Medium/Low synthetic pairs; `consolidate.sh` validated isolated
  worktree creation and shared-summary partition guards; `git status` shows no
  `.neo4j/`, `.worktrees/`, SQLite, or cache files.

## 2026-12-09T16:36:00Z — ingest

- Preserved the Tier 4 upgrade brief verbatim as
  [2026-12-09-tier-4-governed-enterprise.md](/_sources/2026-12-09-tier-4-governed-enterprise.md).
- SHA-256: `aac3a432035e7c2ec79eb607a60d12ac5f716a3b6ef0afa353fcb59ab6315e85`.

## 2026-12-09T16:40:00Z — canonicalize

- Added [/wiki/decisions/0005-tier-4-governed-enterprise.md](/wiki/decisions/0005-tier-4-governed-enterprise.md)
  (`status: stable`, `trust_tier: trusted`, `tenant: default`) and restricted
  governance entity
  [/wiki/entities/enterprise-rbac-policy.md](/wiki/entities/enterprise-rbac-policy.md)
  (`acl: [engram-admin]`).
- Added governance frontmatter (`trust_tier`, `tenant`, `acl`, `verified`) across
  all 13 canonical `wiki/` nodes, linked the new pages in
  [/wiki/mocs/provenance-and-validation.md](/wiki/mocs/provenance-and-validation.md)
  and [/wiki/mocs/retrieval-and-qmd.md](/wiki/mocs/retrieval-and-qmd.md), and
  created 2 new `.claims/` sidecars (13 sidecars, 31 claims total).

## 2026-12-09T16:45:00Z — tier 4 & governance

- Formalized the LinkML ontology in `schema/engram.yaml` and compiled
  `schema/engram.schema.json` and `schema/engram.shacl.ttl` via
  `scripts/compile_schema.py`, plus `schema/allowlist.yaml`.
- Added deterministic Ingress Gate (`scripts/ingress.py`), 5-Stage Write Gate &
  Quarantine (`scripts/write_gate.py`, `_quarantine/`), code-enforced Egress
  RBAC (`scripts/egress.py`), tenant-scoped Neo4j/qmd partitioning
  (`scripts/sync_graph.py`, `scripts/graph_query.py`, `scripts/reindex.sh`),
  OKF v0.2 catalog export (`scripts/export_catalog.py`), and `metrics.jsonl`
  telemetry (`scripts/metrics.py`).
- Added CI governance (`.github/workflows/engram-ci.yml`, `.github/CODEOWNERS`,
  `.markdownlint-cli2.jsonc`) and updated [AGENTS.md](/AGENTS.md) (102 lines).

## 2026-12-09T16:46:00Z — audit

- Ran `scripts/compile_schema.py --check`, `scripts/validate.py --log-metrics`,
  `scripts/write_gate.py --ci`, and `scripts/export_catalog.py --dry-run`:
  **PASS** — 13 nodes, 13 `.claims/` sidecars (31 claims, 0 stale), 12 verified
  OKF v0.2 catalog entries, 0 errors, 0 warnings.
- Negative & RBAC tests: `ingress.py` denied `file:///etc/passwd`, sanitized and
  flagged `untrusted` HTML-comment/zero-width/hidden-CSS/PII/secret payloads;
  `write_gate.py` quarantined unresolved flags (Stage 1), trust-monotonicity
  downgrade (Stage 3), and unparseable 4-eyes JSON (Stage 4); `egress.py`
  hid `/wiki/entities/enterprise-rbac-policy.md` from `engram-reader` and wrong
  `tenant` across `read`, `qmd search`, and Neo4j `graph expand`, while
  wrapping authorized responses in random read-time nonce delimiters.

## 2026-12-09T17:10:00Z — ingest

- Preserved the Tier 5 upgrade brief verbatim as
  [2026-12-09-tier-5-autonomous-graph.md](/_sources/2026-12-09-tier-5-autonomous-graph.md).
- SHA-256: `dd40e7ed0f9780ae687993739827ace1c83e20efbdcf63789adb2a773979488f`.

## 2026-12-09T17:12:00Z — canonicalize

- Added [/wiki/decisions/0006-tier-5-autonomous-graph.md](/wiki/decisions/0006-tier-5-autonomous-graph.md)
  (`status: stable`, `trust_tier: trusted`, `tenant: default`), linked it from
  [/wiki/mocs/provenance-and-validation.md](/wiki/mocs/provenance-and-validation.md),
  [/wiki/mocs/retrieval-and-qmd.md](/wiki/mocs/retrieval-and-qmd.md), and
  [/wiki/mocs/memory-design.md](/wiki/mocs/memory-design.md), and created
  `.claims/decisions/0006-tier-5-autonomous-graph.json` (7 source-span claims;
  14 sidecars, 38 claims total).

## 2026-12-09T17:15:00Z — tier 5 & active defense

- Added offline evidence-anchored dreaming (`scripts/dream.py`), the five-stage
  Error Book (`_errors/error_book.yaml`, `scripts/error_book.py`, integrated into
  `scripts/ingress.py` and `scripts/dream.py`), OKF v0.2 runtime
  `Attested Computation` receipts (`scripts/attest.py`, `_attestations/`),
  `A-MemGuard` `--high-stakes` parallel consensus defense in `scripts/egress.py`
  and `_quarantine/lessons.md`, serialized `scripts/merge_queue.sh`, and the
  18-task continuous benchmark (`eval/golden_tasks.yaml`, `eval/benchmark.py`).
- Guarded [AGENTS.md](/AGENTS.md) strictly below 150 instructions in
  `scripts/validate.py` (`validate_agents_budget`) and added Tier 5 checks plus
  scheduled dreaming to `.github/workflows/engram-ci.yml`.

## 2026-12-09T17:24:00Z — audit

- Verified `compile_schema.py --check`, `validate.py --log-metrics` (14 nodes,
  14 `.claims/` sidecars / 38 claims / 0 stale, 0 orphans, 0 duplicate groups,
  0 open conflicts, 58/150 `AGENTS.md` instructions, 0 errors, 0 warnings),
  `write_gate.py --ci`, `export_catalog.py --dry-run` (13 verified OKF v0.2
  entries), `attest.py verify` (1 receipt, 0 failures), and `error_book.py status`.
- End-to-end checks passed: isolated worktree `dream.py` caught & repaired a
  simulated broken link and flagged Mapmaker bloat; `merge_queue.sh` enforced
  partition boundaries, rebased, validated, and ff-merged; Error Book completed
  `Discover -> Constrain -> Inject -> Verify & Close`; `egress.py --high-stakes`
  blocked a synthetic MINJA payload, logged to `_quarantine/lessons.md`, and
  tracked FP override latency/metrics; `eval/benchmark.py` recorded 18-task
  baseline vs plain `grep` and Decomposition-RAG (`acc=0.583`, `cite=0.833`,
  `tok=21528`, `break_even=60.1 queries`) in `metrics.jsonl`.

