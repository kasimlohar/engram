---
type: Entity
title: "Partner settlement keys"
status: stable
generated:
  by: engram-demo
  at: 2026-03-05T10:18:00Z
verified:
  - by: process:engram-audit
    at: 2026-03-05T12:00:00Z
trust_tier: trusted
tenant: partner-alpha
acl:
  - sec-ops
stale_after: 2027-06-01
sources:
  - id: sec007
    resource: /_sources/2026-03-01-rbac-tenant-isolation-spec.md
    sha256: a32e395c270e07aee7a36601c17508bcf84bf870a0e0b92468df34641afb6a6a
depends_on:
  - /wiki/entities/tenant-rbac-policy.md
---

# Partner settlement keys

Settlement signing keys for `partner-alpha` are scoped strictly to the
`partner-alpha` tenant and `sec-ops` ACL role.[^sec007]

Default tenant callers must never receive snippets or graph neighbors from this node.[^sec007]

[^sec007]: [Tenant Isolation & Zero-Trust Egress Specification (SEC-007)](/_sources/2026-03-01-rbac-tenant-isolation-spec.md)
