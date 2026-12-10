---
name: engram-validate
description: >-
  Run deterministic validation across `engram/` (single-file or full vault): OKF v0.2
  frontmatter, LinkML schema sync, bundle-relative links, SHA-256 source and `.claims/`
  span hashes, attestations, and Error Book status.
---

# engram Validation Runbook

- **Single edited node (fast path):** `engram validate --file <path>`
- **Full vault audit:** `engram validate`
- **LinkML schema drift check:** `engram compile-schema --check`
- **Runtime attestations:** `engram attest verify`
- **Error Book inspection:** `engram error-book status`

Report all `ERROR` findings verbatim; never suppress hash drift, stale claims, or `AGENTS.md` instruction-budget violations.
