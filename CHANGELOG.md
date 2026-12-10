# Changelog

All notable changes to `engram` will be documented in this file.

## [0.5.0] — 2026-12-10

### Added

- Unified Python 3.11+ package (`src/engram/`) and `engram` CLI entrypoint covering the full Tier 5 engine (`init`, `validate`, `reindex`, `sync-graph`, `query`, `ingress`, `write-gate`, `egress`, `dream`, `error-book`, `attest`, `merge-queue`, `export-catalog`, `bench`, `resolve`, `consolidate`, `compile-schema`, `mcp`).
- Cross-platform Python ports of `reindex`, `consolidate`, and `merge-queue` using `pathlib` and atomic filesystem locking.
- Graceful runtime checks and setup hints when optional `qmd` or Neo4j services are unavailable.
- Starter `templates/` (`AGENTS.md`, OKF v0.2 node templates, LinkML/JSON Schema/SHACL/allowlist `schema/`, and Git `post-commit` hook).
- Self-contained synthetic 13-node knowledge graph in `examples/demo-vault/` featuring an intentional `> CONFLICT:`, `.claims/` span-hash sidecars, a quarantined write sample, an Error Book entry, an `Attested Computation` receipt, and `golden_tasks.yaml`.
- Minimal (<20 line) agent integration kits under `integrations/` for Claude Code, OpenCode, Cursor, and GitHub Actions.
- Comprehensive `pytest` suite (`tests/`) covering schema/link/hash validation, mocked Neo4j sync & bi-temporal `as-of` queries, Ingress/Write/Egress security regressions, Error Book retirement, dreaming, attestation, merge queue, and local benchmark runs.
