---
type: Decision
title: "ADR-0001 Polling Outbox Worker"
status: deprecated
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
valid_from: "2026-10-01"
valid_to: "2026-10-15"
related:
  - /wiki/concepts/outbox-pattern.md
sources:
  - id: rfc14
    resource: /_sources/2026-10-01-payments-rfc.md
    sha256: b3cc698939eb975366e95d8125b407100a73379a5bc22d8ace4dc0df6355d692
---

# ADR-0001 — Polling Outbox Worker (Deprecated)

Initially polled PostgreSQL `outbox_events` every 500 ms.[^rfc14] Superseded on `2026-10-15` by [/wiki/decisions/0003-cdc-streaming.md](/wiki/decisions/0003-cdc-streaming.md).
