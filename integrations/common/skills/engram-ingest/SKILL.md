---
name: engram-ingest
description: >-
  Preserve external or internal evidence into `engram/_sources/` via `engram ingress`,
  draft synthesis in `engram/research/`, gate canonical promotions via `engram write-gate`,
  and append chronological entries to `engram/log.md`.
---

# engram Ingest Workflow (Preserve -> Digest -> Log)

1. **Ingress & Sanitize:** Run `engram ingress --source-uri <uri> --slug <slug> --input <file>` (or `--text ...`). Never read raw untrusted sources directly or bypass allowlist/redaction checks.
2. **Digest:** Draft provisional synthesis in `engram/research/YYYY-MM-DD-<slug>.md` with `status: draft` and `sources: [{id, resource, sha256}]`.
3. **Claims & Conflict Check:** Create or update the `engram/.claims/` sidecar with exact `#Lstart-Lend` SHA-256 span hashes; flag contradictions using `> CONFLICT:` callouts.
4. **Write Gate Promotion:** Promote to `engram/wiki/` only after clearing `engram write-gate --candidate <file> --target </wiki/...> --review-json <verdict.json>`.
5. **Log & Validate:** Append an entry to `engram/log.md` and run `engram validate`.
