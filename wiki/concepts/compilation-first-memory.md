---
type: Concept
title: "Compilation-first memory"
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
  - /wiki/concepts/source-hash-provenance.md
  - /wiki/concepts/token-economics.md
  - /wiki/decisions/0001-tier-1-markdown-graph.md
---

# Compilation-first memory

Traditional retrieval-augmented generation behaves like an interpreter: it
chunks documents, retrieves top-k fragments at query time, and re-derives an
answer that disappears when the session ends. A compilation-first memory graph
moves synthesis to ingestion: the agent reads a source once, extracts canonical
claims and entities, revises affected pages, flags contradictions, and commits
the result as plain text.[^research]

The practical unit is a small, linked Markdown page. Frontier models can ingest
one source and update roughly 10–15 interconnected pages in a single pass
without fatigue, which is what makes the compilation step viable.[^research]
The output stays model-agnostic and diffable, so it survives context resets and
provider changes.[^research]

## Where it fits

Compilation-first memory suits durable, interconnected domain knowledge:
architecture decisions, research literature, regulatory mappings, and evolving
theses, where multi-source questions recur over weeks or months.[^research] It
is a poor fit for high-frequency transactional logs, ephemeral conversational
state, massive live document streams, and multi-tenant environments that need
fine-grained row-level access control.[^research]

## Evidence

In a preregistered comparison across 24 papers, an LLM-compiled wiki beat
single-round vector RAG on inter-paper mapping (Δ = +6.625 on a 1–10 scale) and
roughly doubled post-hoc claim-citation alignment (40.2% vs. 18.9%).[^research]
On the first 500 questions of HotpotQA, MuSiQue, and 2WikiMultiHopQA, LLM-Wiki
beat HippoRAG 2, LightRAG, and GraphRAG by 2.0–8.1 F1 points; removing link
traversal cost 11.7–13.8 F1 points, showing that the graph structure—not just
the prose—is doing work.[^research]

The advantage is compositional, not universal. Single-fact lookups show parity
with grep, and unconstrained traversal can multiply query tokens; see
[/wiki/concepts/token-economics.md](/wiki/concepts/token-economics.md).[^research]

[^research]: [Agent-maintained Markdown knowledge graphs — research snapshot](/_sources/2026-12-09-agent-markdown-kg-research.md)
