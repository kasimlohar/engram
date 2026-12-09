---
type: Entity
title: "Aurora Gateway"
status: stable
generated:
  by: engram-demo
  at: 2026-03-05T10:10:00Z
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
aliases:
  - "Aurora Proxy"
sources:
  - id: rfc014
    resource: /_sources/2026-01-10-aurora-architecture-rfc.md
    sha256: 73c3a3f7841856c98d7f4f34c09f721495c6b5be03037323070b6d2d8d57383d
depends_on:
  - /wiki/entities/ledger-service.md
  - /wiki/entities/tenant-rbac-policy.md
related:
  - /wiki/concepts/cache-invalidation-strategy.md
---

# Aurora Gateway

Aurora Gateway is the unified ingress proxy and rate-limiting tier positioned in
front of [/wiki/entities/ledger-service.md](/wiki/entities/ledger-service.md) and
the Webhook Dispatcher.[^rfc014]

Every external tenant request enters through Aurora Gateway, which enforces per-tenant
quotas, idempotency keys, and request signing before forwarding traffic to internal
gRPC backends.[^rfc014]

[^rfc014]: [Aurora API Gateway Architecture RFC (RFC-014)](/_sources/2026-01-10-aurora-architecture-rfc.md)
