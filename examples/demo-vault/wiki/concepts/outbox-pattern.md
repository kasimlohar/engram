---
type: Concept
title: "Transactional Outbox Pattern"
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
related:
  - /wiki/entities/ledger-service.md
  - /wiki/decisions/0001-polling-outbox.md
sources:
  - id: rfc14
    resource: /_sources/2026-10-01-payments-rfc.md
    sha256: b3cc698939eb975366e95d8125b407100a73379a5bc22d8ace4dc0df6355d692
---

# Transactional Outbox Pattern

Persists domain mutations and outbound `outbox_events` rows inside the same PostgreSQL ACID transaction so events are never lost between DB commit and broker publish.[^rfc14]

See [/wiki/decisions/0001-polling-outbox.md](/wiki/decisions/0001-polling-outbox.md) and its successor [/wiki/decisions/0003-cdc-streaming.md](/wiki/decisions/0003-cdc-streaming.md).
