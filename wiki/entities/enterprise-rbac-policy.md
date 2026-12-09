---
type: Entity
title: "Enterprise RBAC and tenant isolation policy"
status: stable
generated:
  by: antigravity
  at: 2026-12-09T16:45:00Z
verified:
  - by: human:kasimlohar
    at: 2026-12-09T16:45:00Z
trust_tier: trusted
tenant: default
acl:
  - engram-admin
valid_from: 2026-12-09T16:45:00Z
stale_after: 2027-06-09
sources:
  - id: brief
    resource: /_sources/2026-12-09-tier-4-governed-enterprise.md
    sha256: aac3a432035e7c2ec79eb607a60d12ac5f716a3b6ef0afa353fcb59ab6315e85
  - id: research
    resource: /_sources/2026-12-09-agent-markdown-kg-research.md
    sha256: 0bb52441c57d08a711da3bc217f910e84461efbb9c3cc7710c5a6fb09329357a
depends_on:
  - /wiki/decisions/0005-tier-4-governed-enterprise.md
related:
  - /wiki/mocs/provenance-and-validation.md
---

# Enterprise RBAC and tenant isolation policy

This restricted governance node (`acl: [engram-admin]`) defines the mandatory
egress authorization rules for `engram/`:

- Every `wiki/` and `research/` page declares `trust_tier`, `tenant`, and `acl`
  in YAML frontmatter validated against `schema/engram.schema.json`.[^brief]
- `scripts/egress.py` filters `qmd` search results, Neo4j `graph_query.py`
  traversals, and direct file reads by caller `tenant` and `acl` intersection
  in deterministic code prior to prompt injection.[^brief][^research]
- Every returned snippet is wrapped in per-call random read-time nonce
  delimiters so dormant payloads cannot execute as instructions.[^brief][^research]

[^brief]: [Tier 4 governed enterprise upgrade brief](/_sources/2026-12-09-tier-4-governed-enterprise.md)
[^research]: [Agent-maintained Markdown knowledge graphs — research snapshot](/_sources/2026-12-09-agent-markdown-kg-research.md)
