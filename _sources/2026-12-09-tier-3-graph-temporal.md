Upgrade the existing Markdown knowledge graph in `engram/` from Tier 2 to Tier 3 by adding a disposable, deterministic graph projection (Neo4j), bi-temporal edge tracking, source-span claim verification (`.claims/`), graph-assisted entity resolution, and worktree-isolated consolidation. Keep Git-tracked Markdown as the sole source of truth—build the graph with zero LLM tokens and never commit database volumes.

### 1. Stand Up a Disposable Graph Projection (Neo4j)
- Add `engram/docker-compose.yml` running a local Neo4j instance with data stored in a `.gitignore`d directory.
- Create `engram/scripts/sync_graph.py` (zero LLM calls, idempotent full/incremental sync from Markdown):
  - Parse every `wiki/` and `research/` file into `:Document` and `:Section` nodes (keyed by bundle-relative path).
  - Materialize standard Markdown links as `:LINKS_TO`, footnote citations as `:CITES`, and YAML frontmatter edges (`depends_on`, `supersedes`, `contradicts`, `related`) as typed, directed relationships carrying optional `valid_from` / `valid_to` properties.
- Update `engram/scripts/reindex.sh` to run `sync_graph.py` alongside `qmd update && qmd embed -c engram` so the Git `post-commit` hook keeps both derived indexes in sync.

### 2. Add Bi-Temporal Fields & Evidence Claims (`engram/.claims/`)
- Extend node and edge YAML conventions with optional `valid_from` and `valid_to` ISO-8601 timestamps so superseded facts remain queryable at historical points in time.
- Create `engram/.claims/` sidecar files (one per canonical page) binding material factual claims to exact source paths, line ranges (e.g., `/_sources/doc.md#L12-L24`), and SHA-256 span hashes.
- Extend `engram/scripts/validate.py` to hash referenced source spans deterministically (zero LLM tokens) and flag affected claims and parent nodes as `stale` whenever underlying source text changes.

### 3. Build Bounded Graph-Query Tools (`engram/scripts/graph_query.py`)
Create a CLI (and optional read-only MCP wrapper) over Neo4j with strict hop and result limits:
- `expand <path> --edges <types> --hops <1..3>` — Bounded multi-hop neighborhood traversal (including inverse edges).
- `path <path_a> <path_b>` — Shortest path across typed relationships.
- `as-of <path> --date <ISO-8601>` — Point-in-time subgraph filtering edges by `valid_from` / `valid_to`.
- `analytics` — Report top hub nodes (degree/centrality), disconnected clusters, and asymmetric contradictions/supersessions.

### 4. Add Graph-Assisted Entity Resolution & Worktree Consolidation
- Extend `engram/scripts/validate.py` (or `engram/scripts/resolve.py`) to score candidate duplicate entities using typed-neighbor Jaccard overlap under a three-band policy:
  - **High confidence:** Flag for human-approved merge (preserve absorbed names in `aliases:` and rewire links).
  - **Medium confidence:** Propose a `SAME_AS` frontmatter link rather than forcing a merge.
  - **Hard veto / low confidence:** Record explicit `DIFFERENT_FROM` edges to prevent repeat false positives.
- Add `engram/scripts/consolidate.sh` to execute offline lint, staleness repair, or entity merges inside an isolated **Git worktree** on a dedicated branch, enforcing single-writer file partitioning and running `validate.py` before proposing a merge to `main`.

### 5. Update `engram/AGENTS.md` for Tier 3 Routing
Keep `engram/AGENTS.md` under 100 lines (preserving inline *why* comments on every rule) and add:
- **Route 5 — Multi-hop & temporal queries:** Use `graph_query.py` (`expand`, `path`, `as-of`, `analytics`) for dependency chains, contradiction tracing, and point-in-time history; keep `grep`/`qmd search` for exact lookups and `qmd query` for semantic recall.
- **Claims discipline:** Never mark a canonical node `verified` while any entry in its `.claims/` sidecar has a mismatched source-span hash.
- **Concurrency rule:** Run background consolidation or parallel multi-agent edits strictly in isolated Git worktrees with one writer per entity file—never edit shared summary tables concurrently.

### 6. Verify End-to-End
Start Neo4j, run `engram/scripts/reindex.sh`, add a `.claims/` sidecar for an existing canonical node, verify one `expand`, one `as-of`, and one `analytics` query via `graph_query.py`, confirm `validate.py` catches a simulated source-span edit, and verify `git status` is clean of database volumes and caches.
