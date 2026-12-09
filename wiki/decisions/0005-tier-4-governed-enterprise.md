---
type: Decision
title: "Adopt Tier 4 governed enterprise schema, security gates, RBAC egress, and catalog export"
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
  - engram-reader
  - engram-editor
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
  - /wiki/decisions/0004-tier-3-graph-temporal.md
  - /wiki/decisions/0002-validator-gate.md
related:
  - /wiki/entities/enterprise-rbac-policy.md
  - /wiki/entities/open-knowledge-format.md
  - /wiki/mocs/provenance-and-validation.md
  - /wiki/mocs/retrieval-and-qmd.md
---

# Adopt Tier 4 governed enterprise schema, security gates, RBAC egress, and catalog export

## Context

Tier 3 added a disposable Neo4j graph projection, bi-temporal tracking, and
source-span claims verification, yet multi-team and untrusted-input workloads
also require formal vocabulary enforcement, deterministic sanitization and
quarantine against indirect prompt injection, and code-enforced RBAC across both
search and graph retrieval.[^brief][^research]

## Decision

Upgrade `engram/` to Tier 4 while keeping Git-tracked OKF v0.2 Markdown as the
sole canonical store:

1. **Formal LinkML schema & governance fields.** Define allowed node types,
   predicates, `trust_tier`, `tenant`, `acl`, `verified`, and `stale_after` in
   `schema/engram.yaml`, compiled deterministically into
   `schema/engram.schema.json` and `schema/engram.shacl.ttl` and enforced by
   `scripts/validate.py`.[^brief]
2. **Deterministic Ingress Gate.** Route external inputs through
   `scripts/ingress.py` against `schema/allowlist.yaml`, redacting PII/secrets,
   stripping zero-width chars, bidi overrides, HTML comments, hidden CSS, and
   Base64 smuggling, propagating weakest `trust_tier`, and wrapping data in
   per-run random nonces.[^brief][^research]
3. **5-Stage Write Gate & Quarantine.** Gate `wiki/` writes in
   `scripts/write_gate.py` across unresolved ingress flags, source/claims
   hashes, trust monotonicity, fail-closed 4-eyes review, and conflict
   escalation—routing failures to `_quarantine/`.[^brief][^research]
4. **Code-enforced Egress RBAC & tenant partitioning.** Enforce caller `tenant`
   and `acl` roles in `scripts/egress.py` and Neo4j/qmd tenant partitions before
   wrapping recalled snippets in read-time nonce delimiters; see
   [/wiki/entities/enterprise-rbac-policy.md](/wiki/entities/enterprise-rbac-policy.md).[^brief][^research]
5. **CI governance, OKF catalog export & telemetry.** Gate PRs via
   `.github/workflows/engram-ci.yml` and `.github/CODEOWNERS`, export verified
   OKF v0.2 nodes with `scripts/export_catalog.py`, and instrument
   `metrics.jsonl`.[^brief][^research]

## Consequences

- **Positive:** untrusted inputs, trust downgrades, and malformed 4-eyes
  reviews fail closed before corrupting canonical `wiki/` history.[^brief]
- **Positive:** confidentiality and tenant isolation hold deterministically in
  code across `qmd`, `graph_query.py`, and direct reads.[^brief][^research]
- **Negative:** external ingestion and canonical PRs require explicit allowlist
  rules, 4-eyes review JSON, and CODEOWNERS approval.[^brief]

## Ruled out

- **Prompt-only access control.** LLMs cannot enforce confidentiality; RBAC must
  filter results in deterministic code before prompt assembly.[^brief][^research]
- **Silent overwrite of quarantined or higher-trust pages.** Trust downgrades
  and unresolved flags must halt into `_quarantine/`.[^brief]

[^brief]: [Tier 4 governed enterprise upgrade brief](/_sources/2026-12-09-tier-4-governed-enterprise.md)
[^research]: [Agent-maintained Markdown knowledge graphs — research snapshot](/_sources/2026-12-09-agent-markdown-kg-research.md)
