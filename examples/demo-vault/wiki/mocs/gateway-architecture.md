---
type: MOC
title: "Gateway architecture"
status: stable
generated:
  by: engram-demo
  at: 2026-03-05T10:00:00Z
verified:
  - by: process:engram-audit
    at: 2026-03-05T12:00:00Z
trust_tier: trusted
tenant: default
acl:
  - engram-reader
  - engram-editor
  - engram-admin
stale_after: 2027-06-01
sources:
  - id: rfc014
    resource: /_sources/2026-01-10-aurora-architecture-rfc.md
    sha256: 73c3a3f7841856c98d7f4f34c09f721495c6b5be03037323070b6d2d8d57383d
related:
  - /wiki/mocs/security-and-governance.md
---

# Gateway architecture

Scope: core entities, rate limiting, caching, and architectural decisions for Aurora Gateway.[^rfc014]

- [/wiki/entities/aurora-gateway.md](/wiki/entities/aurora-gateway.md)
- [/wiki/entities/ledger-service.md](/wiki/entities/ledger-service.md)
- [/wiki/concepts/token-bucket-rate-limiting.md](/wiki/concepts/token-bucket-rate-limiting.md)
- [/wiki/concepts/cache-invalidation-strategy.md](/wiki/concepts/cache-invalidation-strategy.md)
- [/wiki/concepts/idempotent-webhook-delivery.md](/wiki/concepts/idempotent-webhook-delivery.md)
- [/wiki/decisions/0001-adopt-token-bucket-limits.md](/wiki/decisions/0001-adopt-token-bucket-limits.md)
- [/wiki/decisions/0002-adaptive-sliding-window.md](/wiki/decisions/0002-adaptive-sliding-window.md)
- [/wiki/mocs/security-and-governance.md](/wiki/mocs/security-and-governance.md)

[^rfc014]: [Aurora API Gateway Architecture RFC (RFC-014)](/_sources/2026-01-10-aurora-architecture-rfc.md)
