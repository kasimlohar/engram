---
type: Entity
title: "Ledger Service"
status: stable
generated:
  by: engram-demo
  at: 2026-03-05T10:12:00Z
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
  - /wiki/concepts/idempotent-webhook-delivery.md
  - /wiki/entities/aurora-gateway.md
---

# Ledger Service

The Ledger Service processes double-entry settlement postings over PostgreSQL 16
behind [/wiki/entities/aurora-gateway.md](/wiki/entities/aurora-gateway.md).[^rfc014]

To protect against duplicate retries from upstream payment rails, settlement writes
rely on [/wiki/concepts/idempotent-webhook-delivery.md](/wiki/concepts/idempotent-webhook-delivery.md).[^rfc014]

[^rfc014]: [Aurora API Gateway Architecture RFC (RFC-014)](/_sources/2026-01-10-aurora-architecture-rfc.md)
