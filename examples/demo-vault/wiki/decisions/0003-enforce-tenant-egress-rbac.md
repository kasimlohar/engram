---
type: Decision
title: "0003 — Enforce tenant egress RBAC"
status: stable
generated:
  by: engram-demo
  at: 2026-03-05T10:40:00Z
verified:
  - by: process:engram-audit
    at: 2026-03-05T12:00:00Z
valid_from: 2026-03-01
trust_tier: trusted
tenant: default
acl:
  - engram-reader
  - engram-editor
  - engram-admin
stale_after: 2027-06-01
sources:
  - id: sec007
    resource: /_sources/2026-03-01-rbac-tenant-isolation-spec.md
    sha256: a32e395c270e07aee7a36601c17508bcf84bf870a0e0b92468df34641afb6a6a
depends_on:
  - /wiki/entities/aurora-gateway.md
  - /wiki/entities/tenant-rbac-policy.md
---

# 0003 — Enforce tenant egress RBAC

All memory and graph queries must pass deterministic `tenant` and `acl` filtering
defined in [/wiki/entities/tenant-rbac-policy.md](/wiki/entities/tenant-rbac-policy.md)
before any snippet enters an agent context window.[^sec007]

Untrusted inputs are quarantined fail-closed on unresolved sanitization flags,
trust-monotonicity violations, or unparseable 4-eyes reviews.[^sec007]

[^sec007]: [Tenant Isolation & Zero-Trust Egress Specification (SEC-007)](/_sources/2026-03-01-rbac-tenant-isolation-spec.md)
