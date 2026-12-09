---
type: Decision
title: "Adopt a Tier 1 plain-Markdown knowledge graph for engram"
status: deprecated
generated:
  by: claude-code
  at: 2026-12-09T10:41:33Z
verified:
  - by: human:kasimlohar
    at: 2026-12-09T16:35:00Z
trust_tier: trusted
tenant: default
acl:
  - engram-reader
  - engram-editor
  - engram-admin
valid_from: 2026-12-09T10:41:33Z
valid_to: 2026-12-09T12:09:30Z
stale_after: 2027-06-09
sources:
  - id: research
    resource: /_sources/2026-12-09-agent-markdown-kg-research.md
    sha256: 0bb52441c57d08a711da3bc217f910e84461efbb9c3cc7710c5a6fb09329357a
related:
  - /wiki/concepts/compilation-first-memory.md
  - /wiki/concepts/token-economics.md
  - /wiki/decisions/0002-validator-gate.md
---

# Adopt a Tier 1 plain-Markdown knowledge graph for engram

> Superseded by
> [/wiki/decisions/0003-tier-2-hybrid-retrieval.md](/wiki/decisions/0003-tier-2-hybrid-retrieval.md).
> The Markdown source of truth and provenance rules below still apply; the
> retrieval layer now adds a disposable local index.

## Context

`engram/` needs durable memory for decisions, cross-source synthesis, and
ruled-out approaches. Collected research on agent-maintained Markdown graphs
shows real gains for multi-document synthesis, alongside equally real costs:
single-fact lookups gain no measurable advantage over grep, and unconstrained
traversal is token-expensive.[^research] A heavier memory layer would add
operational surface area without fixing provenance.

## Decision

Use a **Tier 1** graph: plain, Git-tracked Markdown navigated with native file
tools. The bundle has four zones: immutable `_sources/`, provisional
`research/`, canonical `wiki/` nodes, and `_archive/` snapshots. No vector
database, external service, or MCP wrapper is part of the storage or retrieval
path.

Pages stay atomic and link narrowly. Source hashes and a deterministic
validator provide the audit trail; embeddings are deliberately out of scope.

## Consequences

- **Positive:** model-agnostic, diffable, portable, and auditable in any editor.
- **Positive:** claim-level footnotes plus source hashes make drift detectable.
- **Negative:** single-fact lookup is no better than grep; do not oversell it.[^research]
- **Negative:** broad agentic traversal can consume roughly 21.2x the query
  tokens of single-round RAG, so traversal must stay bounded.[^research]
- **Guardrail:** stale pages and hash mismatches fail validation. Restore
  evidence before revising canonical claims.

## Ruled out

- **Vector index as the primary store.** Research found early production
  harnesses removed local vector stores because indexes drifted out of sync and
  complicated permissions and reliability.[^research]
- **MCP or hosted-memory wrapper.** It would violate the Tier 1 constraint and
  make the bundle dependent on a runtime.
- **Mirroring fast-changing source code.** The repository stays authoritative;
  engram records decisions and synthesis, not a second copy of the code.

[^research]: [Agent-maintained Markdown knowledge graphs — research snapshot](/_sources/2026-12-09-agent-markdown-kg-research.md)
