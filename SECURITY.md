# Security Policy

## Threat Model & Architectural Boundaries

`engram` treats persistent agent memory as an untrusted-input and privilege-escalation
surface. Security relies on deterministic code gates rather than prompt instructions:

1. **Ingress Gate (`engram ingress`):**
   - Enforces deny-by-default URI rules in `schema/allowlist.yaml`.
   - Deterministically redacts PII and secret patterns (private keys, API tokens, SSNs, emails, phones).
   - Strips prompt-smuggling vectors (zero-width characters, Unicode bidi overrides, HTML comments, hidden CSS, and Base64 smuggling) while recording explicit sanitization flags.
   - Assigns `trust_tier` with weakest-level propagation and wraps outputs in per-run random nonce delimiters.

2. **5-Stage Write Gate (`engram write-gate`):**
   - Blocks canonical `wiki/` writes with unresolved ingress flags, missing/mismatched SHA-256 or `.claims/` span hashes, `trust_tier` downgrades (`untrusted -> trusted`), missing/unparseable or single-model 4-eyes reviews (fail-closed to `_quarantine/`), or unapproved contradictions.

3. **Code-Enforced Egress RBAC & Memory Poisoning Defense (`engram egress`):**
   - Filters all file reads, `qmd` hits, and Neo4j traversals by caller `tenant` and `acl` roles in deterministic Python before any text enters an LLM prompt.
   - Wraps recalled snippets in read-time random nonce delimiters.
   - With `--high-stakes`, runs 3-path parallel consensus (`A-MemGuard`) to detect dormant memory poisoning (e.g., query-conditioned MINJA triggers) and quarantines implicated nodes into `_quarantine/` + `_quarantine/lessons.md`.

## Supported Versions

engram is in Beta (0.x). Security fixes are made in the latest release only, so upgrade with `pip install -U engram-kg` before reporting.

## Reporting a Vulnerability

Please **do not** open a public GitHub issue for security vulnerabilities, prompt-injection
bypasses, or RBAC escapes.

Instead, report vulnerabilities privately through GitHub Security Advisories
(**Security -> Advisories -> Report a vulnerability** on this repository) with:

- A minimal reproduction input or vault fixture
- Affected CLI subcommand(s) or module(s)
- Expected vs. actual gate behavior

Maintainers will acknowledge reports within 72 hours and coordinate a fix before public disclosure.
