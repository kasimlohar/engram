---
type: Concept
title: "Token economics of compiled graphs"
status: stable
generated:
  by: claude-code
  at: 2026-12-09T10:59:32Z
verified:
  - by: human:kasimlohar
    at: 2026-12-09T16:35:00Z
trust_tier: trusted
tenant: default
acl:
  - engram-reader
  - engram-editor
  - engram-admin
stale_after: 2027-06-09
sources:
  - id: research
    resource: /_sources/2026-12-09-agent-markdown-kg-research.md
    sha256: 0bb52441c57d08a711da3bc217f910e84461efbb9c3cc7710c5a6fb09329357a
related:
  - /wiki/concepts/compilation-first-memory.md
  - /wiki/decisions/0001-tier-1-markdown-graph.md
---

# Token economics of compiled graphs

Compiled Markdown graphs are not automatically cheaper. The empirical record
splits by task shape.

## Single-fact lookups: parity with grep

In LangChain's October 2026 evaluation over 111 synthetic insurance documents,
single-passage lookups were effectively tied: grep scored 0.84 accuracy at
$0.020 per correct answer and 9 seconds; OpenWiki scored 0.83 at $0.021 and 12
seconds.[^research] A wiki does not beat grep on this workload.

## Cross-document synthesis: the gain is real

On 50 cross-document dependency questions, grep fell to 0.10 accuracy while
OpenWiki reached 0.52—roughly fivefold—though run-to-run citation consistency
was only 0.25.[^research] Materializing citations into a typed evidence graph
added a further 27% relative accuracy gain over the wiki alone and doubled
citation consistency.[^research]

## Traversal: the 21.2x penalty

In a preregistered comparison using Claude Opus 4.7, a tool-using wiki agent
allowed up to 30 turns consumed 1,651,357 query tokens (127,028 per question)
versus 78,093 tokens (6,007 per question) for single-round RAG—a 21.2x
query-token penalty.[^research] Decomposition-RAG closed much of the accuracy
gap at 3.4x lower query-token cost than the wiki, though it did not recover the
wiki's claim-citation grounding (19.2% vs. 40.2%).[^research]

## Amortization

Compilation front-loads spend. With illustrative ingest budgets of 25,000–60,000
tokens per source and a vendor-reported ~20,000 tokens saved per query on
corporate multi-document tasks, break-even against raw search is roughly
125–300 queries for a 100-source corpus; the range rises with corpus size.[^research]

## Implication

Use the graph for recurring multi-source synthesis, keep pages narrow, bound
traversal, and do not claim a cost win for single-fact lookup. Measure cost per
ingest, cost and latency per query, claim staleness, and accuracy against a
no-wiki baseline.[^research]

[^research]: [Agent-maintained Markdown knowledge graphs — research snapshot](/_sources/2026-12-09-agent-markdown-kg-research.md)
