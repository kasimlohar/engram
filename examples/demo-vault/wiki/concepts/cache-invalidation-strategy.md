---
type: Concept
title: "Cache invalidation strategy"
status: stable
generated:
  by: engram-demo
  at: 2026-03-05T10:22:00Z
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
  - id: aud029
    resource: /_sources/2026-02-04-cache-invalidation-audit.md
    sha256: fb36b499baaa16fc64f7426a3609241a6e95cbfc58228be022b176d519732454
related:
  - /wiki/entities/aurora-gateway.md
---

# Cache invalidation strategy

Routing policy tables in [/wiki/entities/aurora-gateway.md](/wiki/entities/aurora-gateway.md)
require bounded staleness without triggering pub/sub fanout storms.[^rfc014][^aud029]

> CONFLICT: RFC-014 Section 3 mandates deterministic 300-second TTL-only expiration to avoid
> multi-zone pub/sub fanout storms, whereas AUD-029 Section 2 recommends event-driven Redis
> Pub/Sub invalidation with a 15-second fallback TTL because 300-second TTL leaves revoked
> tenant API keys active for up to 5 minutes.

[^rfc014]: [Aurora API Gateway Architecture RFC (RFC-014)](/_sources/2026-01-10-aurora-architecture-rfc.md)
[^aud029]: [Cache Invalidation & Rate Limiter Audit (AUD-029)](/_sources/2026-02-04-cache-invalidation-audit.md)
