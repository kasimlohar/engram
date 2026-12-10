---
type: Decision
title: "0001 — Adopt token bucket limits"
status: deprecated
generated:
  by: engram-demo
  at: 2026-03-05T10:30:00Z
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
depends_on:
  - /wiki/entities/aurora-gateway.md
related:
  - /wiki/concepts/token-bucket-rate-limiting.md
---

# 0001 — Adopt token bucket limits

Aurora Gateway initially adopted a fixed Token Bucket rate limiter at 1,200 requests
per minute (burst 200) per RFC-014.[^rfc014]

This decision was superseded on 2026-02-04 by
[/wiki/decisions/0002-adaptive-sliding-window.md](/wiki/decisions/0002-adaptive-sliding-window.md).[^rfc014]

[^rfc014]: [Aurora API Gateway Architecture RFC (RFC-014)](/_sources/2026-01-10-aurora-architecture-rfc.md)
