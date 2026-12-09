---
type: Decision
title: "Adopt a Tier 3 deterministic Neo4j graph projection, bi-temporal tracking, and source-span claims"
status: stable
generated:
  by: antigravity
  at: 2026-12-09T16:25:00Z
verified:
  - by: human:kasimlohar
    at: 2026-12-09T16:35:00Z
trust_tier: trusted
tenant: default
acl:
  - engram-reader
  - engram-editor
  - engram-admin
valid_from: 2026-12-09T16:25:00Z
stale_after: 2027-06-09
sources:
  - id: brief
    resource: /_sources/2026-12-09-tier-3-graph-temporal.md
    sha256: 9a7c88a445c94bea0c62ce5e318473615b88ba1ba99650201057cec00475ac94
  - id: research
    resource: /_sources/2026-12-09-agent-markdown-kg-research.md
    sha256: 0bb52441c57d08a711da3bc217f910e84461efbb9c3cc7710c5a6fb09329357a
depends_on:
  - /wiki/decisions/0003-tier-2-hybrid-retrieval.md
  - /wiki/decisions/0002-validator-gate.md
related:
  - /wiki/mocs/retrieval-and-qmd.md
  - /wiki/mocs/provenance-and-validation.md
  - /wiki/concepts/source-hash-provenance.md
---

# Adopt a Tier 3 deterministic Neo4j graph projection, bi-temporal tracking, and source-span claims

## Context

Tier 2 hybrid search (`qmd`) resolves paraphrased episodic queries while
keeping Git-tracked Markdown canonical, yet flat search lacks native multi-hop
graph traversal, point-in-time historical queries, and sub-document claim-span
verification.[^brief] Research on evidence-graph projections and claim runtimes
shows that materializing Markdown structure and citations deterministically
with zero LLM tokens improves multi-hop consistency and catches silent claim
staleness at the diff boundary.[^research]

## Decision

Upgrade `engram/` to Tier 3 while keeping Git-tracked Markdown as the sole
source of truth:

1. **Disposable Neo4j graph projection.** Run local Neo4j (`docker-compose.yml`)
   storing volume state in `.gitignore`d `.neo4j/`. Sync `:Document`, `:Section`,
   `:Source`, `:LINKS_TO`, `:CITES`, and typed frontmatter relationships
   deterministically via `scripts/sync_graph.py` inside `scripts/reindex.sh`.[^brief]
2. **Bi-temporal tracking & `.claims/` sidecars.** Support optional `valid_from`
   and `valid_to` ISO-8601 timestamps on nodes and edges, add per-page `.claims/`
   sidecars binding material claims to source line spans and SHA-256 hashes,
   and extend `scripts/validate.py` to flag drifted spans as `stale` and block
   `verified` status until reconciled.[^brief]
3. **Bounded graph queries.** Provide `scripts/graph_query.py` (`expand`, `path`,
   `as-of`, `analytics`) with strict hop (`1..3`) and result (`<= 100`) caps,
   alongside an optional read-only stdio MCP wrapper (`scripts/graph_mcp.py`).[^brief]
4. **Graph-assisted resolution & worktree consolidation.** Score candidate
   duplicates in `scripts/resolve.py` via typed-neighbor Jaccard overlap under
   a three-band policy (`MERGE`, `SAME_AS`, `DIFFERENT_FROM`), and run offline
   consolidation inside isolated Git worktrees via `scripts/consolidate.sh`
   enforcing single-writer file partitioning.[^brief]

## Consequences

- **Positive:** multi-hop dependency, shortest-path, cluster, and `as-of`
  temporal queries execute deterministically with zero LLM indexing tokens.[^brief]
- **Positive:** source-span hashes detect sub-file evidence drift before pages
  can be marked `verified`.[^brief][^research]
- **Negative:** adds a local Docker/Neo4j runtime dependency for graph queries,
  though all Neo4j data remains disposable and rebuildable from Markdown.[^brief]

## Ruled out

- **Using Neo4j as the canonical store.** Database volumes remain `.gitignore`d
  and disposable; Markdown and Git remain authoritative.[^brief]
- **LLM-built graph extraction on index sync.** `sync_graph.py` and `validate.py`
  run strictly deterministically with zero LLM tokens.[^brief]

[^brief]: [Tier 3 graph and temporal upgrade brief](/_sources/2026-12-09-tier-3-graph-temporal.md)
[^research]: [Agent-maintained Markdown knowledge graphs — research snapshot](/_sources/2026-12-09-agent-markdown-kg-research.md)
