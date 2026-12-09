---
type: Entity
title: "Open Knowledge Format (OKF) v0.2"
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
  - /wiki/decisions/0001-tier-1-markdown-graph.md
---

# Open Knowledge Format (OKF) v0.2

OKF is a vendor-neutral interchange specification for Markdown knowledge
bundles, released by Google Cloud as v0.1 on 12 June 2026 and v0.2 on 24 July
2026.[^research] Its goal is producer-consumer interoperability over a
directory of Markdown files, not a runtime or database.

## Shape

- `type` is mandatory and intentionally a freeform string; OKF does not
  register a closed vocabulary.[^research]
- Source provenance is first-class: `sources[]` entries carry IDs, and prose
  cites them with Markdown footnotes.[^research]
- `generated` records the producer and timestamp; optional `verified` entries
  use `human:<id>` or `process:<id>` actors.[^research]
- `status` and `stale_after` encode lifecycle and expiry.[^research]
- Bundle-relative standard Markdown links such as `/tables/customers.md` are
  recommended over wikilinks for portability.[^research]

## Trust model

Consumers derive three tiers from the presence and type of verifiers:
**Unverified**, **Machine-confirmed**, and **Human-reviewed**.[^research]
`stale_after` is a hard expiration timestamp. OKF also separates slow,
document-level verification from runtime attested computation.[^research]

## Limits

Because `type` is freeform and trust fields are optional, two conformant
bundles can use the same word with different meanings.[^research] Teams that
need closed-world types layer stricter schemas—mdbase type definitions, CUE
schemas, or LinkML/SHACL models—over an OKF-compatible layout.[^research]

`engram/` follows this compatible subset: required `type`, `title`, `status`,
`generated`, `stale_after`, and `sources[]`, with optional `verified` and typed
edges.[^research]

[^research]: [Agent-maintained Markdown knowledge graphs — research snapshot](/_sources/2026-12-09-agent-markdown-kg-research.md)
