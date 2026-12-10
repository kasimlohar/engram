---
type: Concept
title: "Token bucket rate limiting"
status: deprecated
generated:
  by: engram-demo
  at: 2026-03-05T10:20:00Z
valid_from: 2026-01-10
valid_to: 2026-02-04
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
  - /wiki/decisions/0001-adopt-token-bucket-limits.md
  - /wiki/decisions/0002-adaptive-sliding-window.md
---

# Token bucket rate limiting

Initial Aurora Gateway traffic used a fixed-capacity Token Bucket configured at
1,200 requests per minute with a burst ceiling of 200 requests stored in Redis with
a 60-second TTL.[^rfc014]

Post-incident load testing showed boundary burst spikes of 2.4x nominal QPS during
tenant batch settlements, prompting replacement on 2026-02-04.[^aud029]

[^rfc014]: [Aurora API Gateway Architecture RFC (RFC-014)](/_sources/2026-01-10-aurora-architecture-rfc.md)
[^aud029]: [Cache Invalidation & Rate Limiter Audit (AUD-029)](/_sources/2026-02-04-cache-invalidation-audit.md)
