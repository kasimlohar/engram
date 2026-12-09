# Changelog

All notable changes to `engram` are documented in this file.

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and uses [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [0.1.0] - 2026-12-09

### Added

- **Decoupled Python package & unified CLI (`src/engram/`):** Packaged Tier 1–5 engine with zero required third-party dependencies (`engram` CLI + `engram-graph-mcp` stdio server) and modular extras (`tier2`, `tier3`, `tier4`, `tier5`).
- **Progressive Vault Scaffolding:** `engram init <dir> --tier <1..5>` and non-destructive `engram upgrade <dir> --to <2..5>`.
- **Tier 1:** OKF v0.2 frontmatter parser/validator, bundle-relative link verification, SHA-256 `_sources/` drift checks, `stale_after` expiration, `AGENTS.md` instruction budget enforcement, and `log.md` appender.
- **Tier 2:** Zero-dep BM25 fallback (`engram search`), optional `qmd` indexing & `post-commit` hook installer (`engram index`), orphan/duplicate/open-`CONFLICT` hygiene checks, and domain MOC templates.
- **Tier 3:** Neo4j graph projection (`sync-graph`), bounded multi-hop/shortest-path/bi-temporal `as-of` and `analytics` queries (`engram query`), `.claims/` line-span SHA-256 verification, and 3-band entity resolution (`resolve`).
- **Tier 4:** LinkML -> JSON Schema/SHACL compiler (`compile-schema`), deterministic sanitization & nonce-delimited `ingress`, fail-closed 5-stage `write-gate` with `_quarantine/`, code-enforced tenant/ACL `egress`, and verified `export-catalog`.
- **Tier 5 (Experimental):** Worktree-isolated `dream` pass with Mapmaker size budgets, 5-stage self-correcting `error-book`, A-MemGuard `--high-stakes` runtime consensus, OKF v0.2 `Attested Computation` receipts (`attest`), serialized `merge-queue`, and no-wiki control `bench`.
- **Ecosystem Starter Kit:** Minimal `<20`-line `integrations/` for Claude Code, OpenCode, Cursor, and GitHub Actions; synthetic `examples/demo-vault/` (12 nodes, 1 seeded conflict, 1 stale claim, 1 `.claims/` sidecar); `tests/` suite.
