---
type: Concept
title: "Bounded Traversal Token Budgeting"
status: stable
generated:
  by: process:demo-compiler
  at: "2026-12-01T10:00:00Z"
verified:
  - by: human:demo-maintainer
    at: "2026-12-01T10:00:00Z"
stale_after: "2099-01-01"
trust_tier: trusted
tenant: default
acl:
  - engram-reader
  - engram-admin
depends_on:
  - /wiki/mocs/reliability.md
sources:
  - id: note
    resource: /_sources/2026-11-01-token-budget-note.md
    sha256: ca58603d016262d6f57f115eb3724d53b438044a263762b52d4fe29f043a35a0
---

# Bounded Traversal Token Budgeting

Enforces a 3-hop ceiling on graph queries and caps snippets to top-5 nodes, pairing BM25 exact lookups with typed frontmatter traversal.[^note]
