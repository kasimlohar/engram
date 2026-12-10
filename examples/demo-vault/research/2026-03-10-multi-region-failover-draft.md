---
type: ResearchNote
title: "Multi-region failover draft"
status: draft
generated:
  by: engram-demo
  at: 2026-03-10T09:00:00Z
trust_tier: semi-trusted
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
related:
  - /wiki/concepts/idempotent-webhook-delivery.md
  - /wiki/entities/aurora-gateway.md
---

# Multi-region failover draft

Preliminary chaos tests indicate active-active regional failover requires
asynchronous idempotency-key replication across regions within 250ms before
promoting standby gateways.[^aud029]

[^aud029]: [Cache Invalidation & Rate Limiter Audit (AUD-029)](/_sources/2026-02-04-cache-invalidation-audit.md)
