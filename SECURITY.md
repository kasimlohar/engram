# Security Policy

## Threat Model

Agent-maintained knowledge graphs face distinct risks compared to static documentation:

1. **Indirect Prompt Injection:** External source documents can embed instructions inside HTML comments, zero-width Unicode characters, bidirectional overrides, hidden CSS elements, or Base64 blobs.
   - *Mitigation (Tier 4):* `engram ingress` strips smuggling vectors deterministically, redacts PII/secrets, assigns `trust_tier` via `schema/allowlist.yaml`, records flags, and wraps payloads in per-run random nonces.
2. **Privilege / Trust Escalation:** Lower-trust external feeds attempting to overwrite or weaken canonical, human-verified `wiki/` nodes.
   - *Mitigation (Tier 4):* `engram write-gate` enforces 5 deterministic checks (zero unresolved ingress flags, SHA-256 provenance, trust monotonicity, fail-closed 4-eyes review from a distinct model, and conflict escalation) and routes rejections to `_quarantine/`.
3. **Dormant Memory Poisoning (MINJA-style Bridging):** Malicious instructions already resident in recalled notes that trigger only on specific runtime queries.
   - *Mitigation (Tier 5):* `engram egress --high-stakes` runs 3 parallel consensus checks (provenance/obfuscation, MINJA signature + `_quarantine/lessons.md`, and citation coherence), quarantines implicated nodes, and supports read-time nonce delimiters.
4. **Confidentiality / Cross-Tenant Leakage:** Prompt instructions alone cannot enforce access control.
   - *Mitigation (Tier 4):* `engram egress` filters reads, lexical/hybrid search hits, and Neo4j graph traversals strictly in code by caller `tenant` and `acl` roles before returning any content.

## Quarantine Handling

- Rejected or consensus-blocked candidates are written as JSON/Markdown artifacts in `_quarantine/`.
- Do not promote or delete quarantined artifacts blindly; inspect root causes and resolve upstream `_sources/` provenance in a human-reviewed PR.

## Reporting a Vulnerability

Please do **not** open public issues for security vulnerabilities or suspected bypasses of `ingress`, `write-gate`, or `egress` RBAC controls.
Instead, use GitHub's **Private Vulnerability Reporting** ("Security" tab -> "Report a vulnerability") with:

- A minimal reproduction vault or test case
- The affected `engram` version and Tier (`1..5`)
- Expected vs. actual gate behavior

We aim to acknowledge reports within 48 hours and provide a fix or mitigation advisory promptly once verified.
