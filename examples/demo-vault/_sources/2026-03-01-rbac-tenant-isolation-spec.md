# Tenant Isolation & Zero-Trust Egress Specification (SEC-007)

Date: 2026-03-01
Author: Security Engineering
Status: Enforced Policy

## 1. Deterministic Tenant & ACL Enforcement
All knowledge and operational records carry mandatory `tenant` and `acl` attributes.
Gateway and memory egress layers must enforce tenant equality and role intersection
in deterministic code before returning snippets or graph neighbors to callers.

## 2. Trust Monotonicity & Quarantine
Untrusted external inputs are sanitized at ingress and assigned `trust_tier: untrusted`.
Lower-trust inputs must never overwrite or downgrade `trusted` canonical records;
any suspicious obfuscation or unparseable 4-eyes review routes fail-closed into
`_quarantine/` for human review.

## 3. Partner Settlement Keys
Partner settlement signing keys for `partner-alpha` are restricted strictly to the
`partner-alpha` tenant and `sec-ops` role. Default readers must never receive
snippets or graph neighbors referencing `partner-alpha` nodes.
