# engram AGENTS.md (Tier 3 — Graph Projection & Claims)

## Contract

- Keep Git-tracked OKF v0.2 Markdown as the sole source of truth; Neo4j and `qmd` remain disposable projections <!-- why: derived stores rebuild deterministically from Git with zero lock-in -->
- Preserve `_sources/` immutable with SHA-256 verification and stage drafts in `research/` before promoting to `wiki/` <!-- why: unmodified evidence and staged drafts isolate extraction mistakes -->
- Never mark a canonical `wiki/` node `verified` while any entry in its `.claims/` sidecar has a mismatched span hash <!-- why: source edits silently invalidate grounded claims unless flagged stale -->
- Flag contradictions using `> CONFLICT:` callouts, track `valid_from`/`valid_to` on superseded facts, and append to `log.md` <!-- why: bi-temporal edges preserve historical truth alongside current state -->
- Run background consolidation or parallel edits only in isolated Git worktrees with one writer per entity file <!-- why: concurrent edits on shared summary tables corrupt graph structure -->

## Retrieval Routes

- Exact terms: use `grep`/`glob` or `engram search --mode bm25` (Route 1) <!-- why: BM25 and grep guarantee exact lexical recall -->
- Paraphrased recall: use `engram search --mode hybrid` (`qmd query`) and open top 2-5 hits, with exact fallback (Routes 2-3) <!-- why: keeps query token spend bounded -->
- Direct hops: follow `/wiki/...` links and typed frontmatter edges (Route 4) <!-- why: direct edge following needs no external index -->
- Multi-hop & temporal queries: use `engram query {expand,path,as-of,analytics}` (Route 5) <!-- why: deterministic zero-LLM graph traversal traces dependencies and history cleanly -->
- Verification: run `engram validate` before every commit and keep inline `why` comments on every rule <!-- why: CI gates and rule hygiene enforce graph invariants continuously -->
