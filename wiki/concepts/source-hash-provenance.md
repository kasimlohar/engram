---
type: Concept
title: "Source-hash provenance"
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
  - /wiki/entities/open-knowledge-format.md
  - /wiki/decisions/0002-validator-gate.md
---

# Source-hash provenance

Every canonical claim should be traceable to a byte-exact original. This bundle
implements that with four pieces:

1. **Immutable sources.** Raw input is stored verbatim under `_sources/` and is
   never edited or overwritten.
2. **Content hash.** Each source records its SHA-256; a changed byte appears as
   drift.
3. **Claim-level citation.** Frontmatter `sources[]` entries map short IDs to
   files and hashes; prose cites them as `[^id]` footnotes.
4. **Freshness.** `generated`, optional `verified`, and `stale_after` make
   authorship, review, and expiry explicit.

Rewriting a source into a summary before preserving the raw original destroys
the audit trail needed to correct extraction errors later.[^research]

## Why hashes, not just links

A link says where a file is; a hash says which bytes were interpreted. That
distinction matters when an agent treats persistent memory as verified prior
experience. In a vendor evaluation of OpenWiki's Claims Runtime, source-hash
grounding raised supported claims from 92.9% to 97.8%, cut stale claims from
3.5% to 0.5%, and eliminated measured hallucinations (0.7% to 0%).[^research]

The evidence is vendor-reported and should be read with provenance in mind, but
the mechanism is deterministic: code can recompute a digest without trusting
the model that wrote the page.[^research]

## Trust tiers

OKF v0.2 derives three trust tiers from structured actor identifiers:
**Unverified** when `verified` is missing, **Machine-confirmed** when only
non-human verifiers exist, and **Human-reviewed** when at least one
`human:<id>` verifier is present.[^research] `stale_after` is a hard expiration,
not a soft reminder.

## Operating rule

If a hash fails, stop. Treat the source as suspect, log the failure, and do not
revise canonical claims until provenance is restored. This is the difference
between evidence-anchored consolidation and plausible rewriting.[^research]

[^research]: [Agent-maintained Markdown knowledge graphs — research snapshot](/_sources/2026-12-09-agent-markdown-kg-research.md)
