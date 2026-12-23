# Changelog

All notable changes to `engram` will be documented in this file.

## [Unreleased]

## [0.7.1] — 2026-12-23

No change to the on-disk format, so no migration is needed.

### Changed

- `LICENSE` is now the exact Apache License 2.0 text from apache.org. The previous file had reworded passages and no appendix, so GitHub could not detect the license.
- **README is now a short entry page.** The data flow, Vault layout, and sample Node moved to [`docs/architecture.md`](docs/architecture.md); the full command reference to [`docs/cli.md`](docs/cli.md); and the agent integration table to [`docs/integrations.md`](docs/integrations.md).
- The quickstart starts with `engram init`, which needs no clone. The demo Vault's `egress read` step uses `wiki/entities/...` without a leading `/`, which Git Bash on Windows rewrote into a Windows path.
- The README on PyPI now uses absolute links and images pinned to the release tag. They are rewritten at build time by `hatch-fancy-pypi-readme`, a build-only dependency; runtime dependencies are still empty.
- Glossary: an **Error Entry** moves through discovery, attribution, constraint, **injection** (was "activation") and closure, matching `engram error-book inject`.

### Added

- Community files: `CODE_OF_CONDUCT.md` (Contributor Covenant 2.1), issue templates for bugs and feature requests with a private route for security reports, a pull request template, and `CITATION.cff`.
- The README opens with a plain tagline and a short list of what engram is for, and adds a **Why engram** comparison with other approaches to agent memory, a **What memory looks like** sample Node and Claim, a **Connect your agent** section, a **Citation** section, and a PyPI downloads badge.
- PyPI now lists Homepage, Documentation, Changelog, Issues and Source links, and a summary that matches the README tagline.
- The README is written for a first-time reader: a plain-language intro that says who engram is for, Installation and Quickstart first (with the clone step the demo needs), a short table of engram's own terms, a note that your agent writes the notes, a fairer comparison table, and the benchmark labelled as a demo smoke test.
- CI also runs the tests on Windows and macOS, uses current `actions/checkout` and `actions/setup-python` versions (the old ones ran on deprecated Node.js 20), stops a job after 20 minutes, and cancels superseded pull request runs.
- The release workflow refuses a tag that is not on `main` or has no `CHANGELOG.md` section, before anything is published.
- The GitHub Actions template for Vaults pins `engram-kg~=0.7.0`, runs once per pull request instead of twice, and stops after 15 minutes.
- CI and the release workflow now test Python 3.14, and the package lists it as supported. `SECURITY.md` says which versions get security fixes, and version headings in this changelog link to their tags.
- A `v*` tag now also creates a GitHub Release with that version's changelog notes and the built distributions. Dependabot keeps the workflow actions current.
- `tests/test_readme.py` runs the README quickstart and compares its sample output (ignoring latency). It also checks that `docs/cli.md` lists every command with the right *(experimental)* label.
- CI runs `twine check --strict` on the built distributions, checks that the wheel's README metadata has no relative links left, and checks `#anchor` links in the docs.
- `assets/demo.tape` re-records the demo GIF with `vhs`.

## [0.7.0] — 2026-12-17

### Changed

- **Location decides type and status (on-disk contract change, [ADR 0001](docs/adr/0001-location-defines-canonical-status.md)).** `engram validate` (full and `--file`) now rejects:
  - in `wiki/`: any type other than `Concept`, `Entity`, `Decision` or `MOC` (a `ResearchNote` is never canonical), and any status other than `stable` or `deprecated`;
  - in `research/`: any status other than `draft`. Any Node type may be staged there, so drafting a Concept, Entity, Decision or MOC in `research/` before Promotion is valid.
- **Write Gate Stage 2** checks the same rules before trust and review stages run. A Promotion (new `wiki/` Node) must be `stable`; an update to an existing Canonical Node may be `stable` or `deprecated`. Rejected candidates are quarantined as before. `engram write-gate --ci` reports the same `wiki/` violations.
- `engram validate --file` now checks Nodes under `_archive/` for `status: archived`, matching the full-Vault check added in 0.6.0.
- Glossary: new terms **Staging Area**, **Staged Node** and **Deprecation**; **Promotion** now starts from a Staged Node.

### Migration

- Run `engram validate`. For each new error:
  - `wiki/` Node with `status: draft`: move it to `research/` until it is ready, or set `status: stable` if it already is.
  - `wiki/` Node of type `ResearchNote`: rewrite it as a Concept, Entity, Decision or MOC, or move it back to `research/`.
  - `research/` Node with `stable`, `deprecated` or `archived`: set `status: draft`, or promote it into `wiki/` through the Write Gate.

## [0.6.0] — 2026-12-17

### Changed

- **Distribution renamed to `engram-kg`** on PyPI, because `engram` is taken by an unrelated package. The import name (`import engram`) and the `engram` CLI are unchanged. The GitHub Actions integration kit now installs `engram-kg`.
- **Archived Nodes (on-disk contract change).** `engram resolve apply-merge` now sets `status: archived` on the Node it moves into `_archive/`, and `engram validate` fails any Node under `_archive/` whose status is not `archived`. The `validate` JSON summary gains an `archived_nodes` count.
- `dream`, `consolidate`, `merge-queue`, `error-book`, `attest`, `bench`, and `mcp` are labelled **experimental** in `--help` and the README.
- Docs, CLI help, and messages use the vocabulary in the new [`GLOSSARY.md`](GLOSSARY.md) ("vault-relative" paths, "Node"). Validation messages that tests or scripts may match changed: `escapes the engram vault root`, `orphan Node: ...`, and `canonical stable wiki/ Node must include a verified entry`.
- The MCP server reports the package version instead of a hard-coded `0.5.0`.

### Added

- `GLOSSARY.md` and the first ADRs under `docs/adr/`.
- A README **Compatibility** section defining the stable contract: Vault layout, Node frontmatter, and the `.claims/` sidecar schema.

### Migration

- If you archived Nodes with an earlier version, set `status: archived` in the frontmatter of every `.md` file under `_archive/`, then run `engram validate`.

## [0.5.0] — 2026-12-10

### Added

- Unified Python 3.11+ package (`src/engram/`) and `engram` CLI entrypoint covering the full Tier 5 engine (`init`, `validate`, `reindex`, `sync-graph`, `query`, `ingress`, `write-gate`, `egress`, `dream`, `error-book`, `attest`, `merge-queue`, `export-catalog`, `bench`, `resolve`, `consolidate`, `compile-schema`, `mcp`).
- Cross-platform Python ports of `reindex`, `consolidate`, and `merge-queue` using `pathlib` and atomic filesystem locking.
- Graceful runtime checks and setup hints when optional `qmd` or Neo4j services are unavailable.
- Starter `templates/` (`AGENTS.md`, OKF v0.2 node templates, LinkML/JSON Schema/SHACL/allowlist `schema/`, and Git `post-commit` hook).
- Self-contained synthetic 13-node knowledge graph in `examples/demo-vault/` featuring an intentional `> CONFLICT:`, `.claims/` span-hash sidecars, a quarantined write sample, an Error Book entry, an `Attested Computation` receipt, and `golden_tasks.yaml`.
- Minimal (<20 line) agent integration kits under `integrations/` for Claude Code, OpenCode, Cursor, and GitHub Actions.
- Comprehensive `pytest` suite (`tests/`) covering schema/link/hash validation, mocked Neo4j sync & bi-temporal `as-of` queries, Ingress/Write/Egress security regressions, Error Book retirement, dreaming, attestation, merge queue, and local benchmark runs.

[Unreleased]: https://github.com/kasimlohar/engram/compare/v0.7.1...HEAD
[0.7.1]: https://github.com/kasimlohar/engram/compare/v0.7.0...v0.7.1
[0.7.0]: https://github.com/kasimlohar/engram/compare/v0.6.0...v0.7.0
[0.6.0]: https://github.com/kasimlohar/engram/releases/tag/v0.6.0
