---
type: Entity
title: "Tenant RBAC policy"
status: stable
generated:
  by: engram-demo
  at: 2026-03-05T10:15:00Z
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
  - /wiki/decisions/0003-enforce-tenant-egress-rbac.md
---

# Tenant RBAC policy

Every node carries mandatory `tenant` and `acl` attributes enforced in deterministic
code prior to prompt assembly or graph traversal.[^sec007]

Untrusted inputs enter with `trust_tier: untrusted` and cannot overwrite or downgrade
`trusted` canonical nodes; suspicious obfuscation or unparseable 4-eyes review
verdicts route fail-closed to `_quarantine/`.[^sec007]

[^sec007]: [Tenant Isolation & Zero-Trust Egress Specification (SEC-007)](/_sources/2026-03-01-rbac-tenant-isolation-spec.md)
