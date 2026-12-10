---
type: MOC
title: "Security and governance"
status: stable
generated:
  by: engram-demo
  at: 2026-03-05T10:05:00Z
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
  - id: sec007
    resource: /_sources/2026-03-01-rbac-tenant-isolation-spec.md
    sha256: a32e395c270e07aee7a36601c17508bcf84bf870a0e0b92468df34641afb6a6a
related:
  - /wiki/mocs/gateway-architecture.md
---

# Security and governance

Scope: deterministic tenant isolation, egress RBAC, trust monotonicity, and settlement key boundaries.[^sec007]

- [/wiki/entities/tenant-rbac-policy.md](/wiki/entities/tenant-rbac-policy.md)
- [/wiki/entities/partner-settlement-keys.md](/wiki/entities/partner-settlement-keys.md)
- [/wiki/decisions/0003-enforce-tenant-egress-rbac.md](/wiki/decisions/0003-enforce-tenant-egress-rbac.md)
- [/wiki/mocs/gateway-architecture.md](/wiki/mocs/gateway-architecture.md)

[^sec007]: [Tenant Isolation & Zero-Trust Egress Specification (SEC-007)](/_sources/2026-03-01-rbac-tenant-isolation-spec.md)
