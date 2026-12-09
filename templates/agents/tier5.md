# engram AGENTS.md (Tier 5 — Self-Evolving Autonomous Graph)

## Contract & Security Boundaries

- Keep Git-tracked OKF v0.2 Markdown as the sole source of truth and never commit `.neo4j/`, `.worktrees/`, `.qmd/`, or SQLite files <!-- why: human-auditable Git text must remain canonical while indexes rebuild deterministically -->
- Enforce `engram ingress` -> `engram write-gate` -> `engram egress` boundaries on all external reads/writes <!-- why: deterministic code gates prevent injection smuggling, trust downgrades, and ACL leaks -->
- Ground every claim in immutable `_sources/` and `.claims/` span hashes; never mark nodes `verified` with stale or mismatched spans <!-- why: prevents plausible hallucination edits from overwriting recorded evidence -->
- Run `engram dream` inside isolated Git worktrees for PR review, auditing broken links, missing hubs, and Mapmaker size budgets <!-- why: automated maintenance without human PR gating causes cascading silent drift -->
- Record recurring failures in `_errors/error_book.yaml` via `engram error-book`, inject temporary constraints, and auto-retire after `N` clean runs <!-- why: prevents catastrophic remembering and unbounded prompt bloat; retire_when=status=closed -->
- Use `engram egress --high-stakes` (A-MemGuard 3-path consensus) on sensitive queries and record `_quarantine/lessons.md` alerts; attach `--attest` for `_attestations/` receipts <!-- why: runtime consensus catches dormant query-only MINJA poisoning outside static wiki prose -->
- Serialize multi-agent branches via `engram merge-queue` enforcing single-writer file partitioning (no parallel shared summary edits) <!-- why: concurrent edits across agents corrupt indexes and frontmatter edges -->
- Run `engram bench` against the no-wiki `grep` control to monitor accuracy, citation alignment, and token amortization <!-- why: verifies graph overhead continues paying off empirically -->

## Retrieval & Verification

- Use BM25/`grep` for exact facts, top-k hybrid recall with exact fallback for paraphrased lookup, and `engram query` for bounded multi-hop/temporal tracing <!-- why: preserves grep parity on single facts while accelerating multi-source synthesis -->
- Reserve frontier models for cross-document synthesis and independent 4-eyes review; use compact models for classification and linting <!-- why: cuts ingestion cost and guarantees 4-eyes reviewer diversity -->
- Run `engram validate` before every commit; keep this file strictly under 150 instructions with inline `why` comments <!-- why: hard cap prevents context dilution as rules evolve -->
