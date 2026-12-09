---
type: Concept
title: "Idempotency Keys"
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
  - /wiki/entities/gateway-api.md
  - /wiki/decisions/0002-idempotent-retries.md
sources:
  - id: rfc14
    resource: /_sources/2026-10-01-payments-rfc.md
    sha256: b3cc698939eb975366e95d8125b407100a73379a5bc22d8ace4dc0df6355d692
---

# Idempotency Keys

Client-generated UUIDs (`Idempotency-Key`) let retries replay deterministic settlement responses safely without double-charging accounts.[^rfc14]
