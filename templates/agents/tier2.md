# engram AGENTS.md (Tier 2 — Hybrid Search)

## Contract

- Store decision provenance and cross-source synthesis here rather than mirroring source code; preserve `_sources/` immutable <!-- why: wikis compound only on cross-source synthesis and require unmodified evidence -->
- Draft in `research/` (`status: draft`) before promoting canonical `wiki/` nodes with OKF v0.2 frontmatter and `[^id]` citations <!-- why: staging isolates unverified claims and keeps citations auditable -->
- Organize domain entry points in `wiki/mocs/` using short focused hubs instead of one giant `index.md` <!-- why: scoped domain hubs outperform global tables as vaults grow -->
- Flag contradictions with `> CONFLICT:` callouts, append to `log.md`, and keep every rule annotated with `<!-- why: ... -->` <!-- why: explicit conflict markers and rule hygiene prevent silent rot -->

## Retrieval Routes

- Exact terms or existence checks: use `grep`/`glob` or `engram search --mode bm25` <!-- why: avoids neural reranker overhead and demotion of exact strings -->
- Paraphrased recall: use `engram search --mode hybrid` (or `qmd query`), inspect snippets first, and open top 2-5 pages <!-- why: bounded progressive disclosure prevents context bloat -->
- Mandatory exact fallback: re-run BM25/`grep` whenever hybrid search looks weak before concluding a topic is absent <!-- why: semantic rerankers can miss rare identifiers -->
- Relationship traversal: follow `/wiki/...` links and typed edges (`depends_on`, `supersedes`, `contradicts`, `related`) <!-- why: explicit links trace causal chains deterministically -->
- Verification: run `engram validate` before committing and use an isolated branch for bulk lint edits <!-- why: deterministic checks catch orphans, duplicates, and broken links early -->
