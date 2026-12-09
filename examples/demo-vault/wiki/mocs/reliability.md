---
type: MOC
title: "Reliability and Token Budgeting MOC"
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
sources:
  - id: rfc14
    resource: /_sources/2026-10-01-payments-rfc.md
    sha256: b3cc698939eb975366e95d8125b407100a73379a5bc22d8ace4dc0df6355d692
  - id: note
    resource: /_sources/2026-11-01-token-budget-note.md
    sha256: ca58603d016262d6f57f115eb3724d53b438044a263762b52d4fe29f043a35a0
---

# Reliability and Token Budgeting MOC

Domain hub for retries, idempotency guarantees, and bounded agent traversal.[^rfc14][^note]

## Nodes

- [/wiki/concepts/idempotency-keys.md](/wiki/concepts/idempotency-keys.md)
- [/wiki/concepts/token-budgeting.md](/wiki/concepts/token-budgeting.md)
- [/wiki/decisions/0002-idempotent-retries.md](/wiki/decisions/0002-idempotent-retries.md)
- See also: [/wiki/mocs/architecture.md](/wiki/mocs/architecture.md)
