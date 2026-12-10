---
type: Decision
title: "0002 — Adaptive sliding window rate limiter"
status: stable
generated:
  by: engram-demo
  at: 2026-03-05T10:35:00Z
verified:
  - by: process:engram-audit
    at: 2026-03-05T12:00:00Z
valid_from: 2026-02-04
trust_tier: trusted
tenant: default
acl:
  - engram-reader
  - engram-editor
  - engram-admin
stale_after: 2027-06-01
sources:
  - id: aud029
    resource: /_sources/2026-02-04-cache-invalidation-audit.md
    sha256: fb36b499baaa16fc64f7426a3609241a6e95cbfc58228be022b176d519732454
supersedes:
  - target: /wiki/decisions/0001-adopt-token-bucket-limits.md
    valid_from: 2026-02-04
depends_on:
  - /wiki/entities/aurora-gateway.md
---

# 0002 — Adaptive sliding window rate limiter

Effective 2026-02-04, [/wiki/entities/aurora-gateway.md](/wiki/entities/aurora-gateway.md)
replaces the fixed Token Bucket limiter with an Adaptive Sliding Window algorithm
capped at 1,500 requests per minute with a 10-second sub-window decay.[^aud029]

This eliminates the 2.4x boundary burst spikes observed during batch settlements.[^aud029]

[^aud029]: [Cache Invalidation & Rate Limiter Audit (AUD-029)](/_sources/2026-02-04-cache-invalidation-audit.md)
