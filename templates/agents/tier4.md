# engram AGENTS.md (Tier 4 — Governed Enterprise)

## Contract & Security Boundaries

- Keep Git-tracked OKF v0.2 Markdown as the sole source of truth and never commit `.neo4j/`, `.qmd/`, or SQLite caches <!-- why: Markdown stays auditable in Git while derived indexes stay disposable -->
- Enforce Ingress -> Write Gate -> Egress boundaries: sanitize external sources via `engram ingress`, validate promotions with `engram write-gate`, and recall strictly via `engram egress` <!-- why: prompt rules alone cannot guarantee confidentiality or block injection smuggling -->
- Uphold trust monotonicity and fail-closed 4-eyes review on canonical writes; route conflicts or blocks to `_quarantine/` and human PR review <!-- why: untrusted sources must never downgrade or poison trusted knowledge -->
- Enforce `engram egress` tenant and ACL filtering deterministically in code with read-time nonce delimiters <!-- why: prevents dormant payloads inside recalled text from executing as instructions -->
- Keep schema in `schema/engram.yaml` synchronized (`engram compile-schema --check`) and ground `verified` nodes in `.claims/` span hashes <!-- why: typed schemas prevent cross-team vocabulary drift -->
- Run multi-writer edits strictly in isolated Git worktrees (one writer per entity file) and log every operation in `log.md` <!-- why: prevents concurrent merge corruption and preserves audit trail -->

## Retrieval & Model Tiering

- Route lookups across exact BM25 (`engram search`), bounded top-k hybrid recall (`qmd`), and graph traversal (`engram query {expand,path,as-of,analytics}`) <!-- why: bounded retrieval avoids 21x unconstrained traversal token penalties -->
- Use lightweight models for classification, linking, and linting; reserve frontier models for synthesis and distinct-model 4-eyes review <!-- why: independent reviewer separation improves safety while cutting cost -->
- Validate before every commit via `engram validate` and retain inline `<!-- why: ... -->` comments on every rule <!-- why: keeps governance enforceable within strict instruction budgets -->
