---
type: Decision
title: "ADR-0002 Idempotent Retries and Backoff"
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
  - /wiki/concepts/idempotency-keys.md
sources:
  - id: rfc14
    resource: /_sources/2026-10-01-payments-rfc.md
    sha256: b3cc698939eb975366e95d8125b407100a73379a5bc22d8ace4dc0df6355d692
---

# ADR-0002 — Idempotent Retries and Backoff

Gateway API enforces client `Idempotency-Key` UUIDs and uses bounded exponential backoff (base 100 ms, factor 2, max 4 attempts) on 503 responses.[^rfc14]

Current replay TTL claim awaiting `.claims/` reconciliation: previously documented as 24-hour replay TTL before the 2026-11-15 extension to 72 hours.[^rfc14]
