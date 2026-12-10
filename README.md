<div align="center">

# engram

**Git-backed, OKF v0.2-compatible Markdown knowledge graph for AI agents.**

[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776AB?style=flat-square&logo=python&logoColor=white)](https://www.python.org/)
[![OKF v0.2](https://img.shields.io/badge/OKF-v0.2-0f766e?style=flat-square)](templates/schema/engram.yaml)
[![CI](https://img.shields.io/github/actions/workflow/status/kasimlohar/engram/ci.yml?style=flat-square&label=CI)](.github/workflows/ci.yml)
[![License: Apache-2.0](https://img.shields.io/badge/License-Apache_2.0-blue?style=flat-square)](LICENSE)

[Overview](#overview) • [Setup](SETUP.md) • [Quickstart](#quickstart) • [CLI Reference](#cli-reference) • [Agent Integration](#agent-integration) • [External Projections](#external-projections) • [When to Use](#when-to-use)

<img src="assets/demo.gif" alt="engram CLI demo running validate, attest verify, and grep benchmark on examples/demo-vault" width="860" />

</div>

`engram` shifts agent memory from stateless query-time chunking to **compilation-first synthesis**. Raw evidence is preserved immutably in Git, compiled into atomic [OKF v0.2](templates/schema/engram.yaml) Markdown nodes with SHA-256 claim-span hashes, and guarded by deterministic Ingress, Write, and Egress gates—requiring zero third-party Python runtime dependencies.

> [!IMPORTANT]
> Git-tracked Markdown is always the canonical source of truth. Derived `qmd` hybrid search indexes and Neo4j graph projections are disposable caches and never authoritative.

---

## Overview

Plain Markdown wikis break down in production along predictable failure modes: silent claim staleness beneath code changes, unconstrained traversal multiplying query tokens, concurrent-write collisions, instruction bloat, and persistent memory-poisoning attacks (such as query-only MINJA injections).

`engram` addresses those gaps in code rather than relying on prompt rules alone:

```text
External Inputs ──▶ engram ingress (allowlist, PII/secret redaction, obfuscation strip, nonce)
                        │
                        ▼
                   _sources/ (immutable SHA-256 evidence)
                        │
                        ▼
                   engram write-gate (5-stage check: flags, SHA-256/.claims/, trust monotonicity,
                                      fail-closed 4-eyes review, conflict escalation)
                        │
          ┌─────────────┴─────────────┐
          ▼                           ▼
   _quarantine/               wiki/ + .claims/ + _errors/
   (rejected writes)          (canonical OKF v0.2 Markdown)
                                      │
                ┌─────────────────────┼─────────────────────┐
                ▼                     ▼                     ▼
        qmd (hybrid search)    Neo4j (bi-temporal)    engram dream / merge-queue
        [disposable index]     [disposable graph]     [isolated Git worktrees]
                │                     │
                └──────────┬──────────┘
                           ▼
                    engram egress (code-enforced tenant/ACL RBAC,
                                   read-time nonces, A-MemGuard consensus,
                                   OKF v0.2 Attested Computation receipts)
```

### Vault Anatomy

| Directory / File | Mutability | Role |
| :--- | :--- | :--- |
| `_sources/` | Immutable | Verbatim raw evidence hashed by SHA-256 and `.ingress/` receipts |
| `research/` | Provisional | Staging drafts (`status: draft`) before promotion to `wiki/` |
| `wiki/` | Write-gated | Canonical `concepts/`, `entities/`, `decisions/`, and domain `mocs/` |
| `.claims/` | Deterministic | Line-range `#Lstart-Lend` SHA-256 span sidecars preventing silent drift |
| `_archive/` | Immutable | Superseded historical snapshots linked via `valid_from` / `valid_to` |
| `_quarantine/` | Append/review | Rejected writes and A-MemGuard `lessons.md` anomaly signatures |
| `_errors/` | Managed loop | Five-stage Error Book (`error_book.yaml`) with automatic rule retirement |
| `_attestations/` | Append-only | Runtime OKF v0.2 `Attested Computation` execution receipts |
| `schema/` | Human-owned | LinkML ontology (`engram.yaml`), compiled JSON Schema/SHACL, URI allowlist |

<p align="center">
  <img src="assets/obsidian-graph.png" alt="Obsidian graph view of examples/demo-vault showing wiki nodes in teal, _sources in amber, research drafts in purple, and isolated _quarantine nodes in red" width="840" /><br />
  <sub><em>Optional: because every node is plain Git Markdown with wikilinks, any vault opens natively in Obsidian (<code>wiki/</code> in teal, <code>_sources/</code> in amber, <code>research/</code> in purple, isolated <code>_quarantine/</code> in red).</em></sub>
</p>

---

## Installation

Requires **Python 3.11+**. All validation, security gates, dreaming, Error Book, attestation, catalog export, integration hooks, and local benchmark commands ship in one standard package with zero mandatory runtime dependencies.

```bash
pip install -e .
```

Or with `uv`:

```bash
uv sync
```

For full platform-specific installation (Windows PowerShell, macOS/Linux, global `PATH` setup, optional `qmd`/Neo4j configuration, and troubleshooting), see [`SETUP.md`](SETUP.md).

---

## Quickstart

The repository ships a synthetic 13-node knowledge graph in [`examples/demo-vault/`](examples/demo-vault/) showcasing domain MOCs, bi-temporal decisions, an intentional `> CONFLICT:` callout, `.claims/` sidecars, a quarantined sample, an Error Book entry, and an `Attested Computation` receipt.

Run these commands from the repository root:

```bash
engram validate --root examples/demo-vault
engram validate --file examples/demo-vault/wiki/entities/aurora-gateway.md
engram attest --root examples/demo-vault verify
engram error-book --root examples/demo-vault status
engram export-catalog --root examples/demo-vault --dry-run
engram egress --root examples/demo-vault read /wiki/entities/aurora-gateway.md --tenant default --roles engram-reader
engram egress --root examples/demo-vault search "Sliding Window" --tenant default --roles engram-reader
engram bench --root examples/demo-vault --baseline grep --dry-run
```

> [!TIP]
> Pass `--high-stakes` to `engram egress read|search|graph` to enable 3-path parallel `A-MemGuard` consensus checking for dormant injection payloads before recalled text enters an agent context window.

Initialize a new standalone vault in any directory:

```bash
engram init /tmp/my-vault
engram validate --root /tmp/my-vault
```

---

## CLI Reference

| Command | Purpose | External Deps |
| :--- | :--- | :--- |
| `engram init` | Scaffold a complete vault from [`templates/`](templates/) | None |
| `engram validate` | Validate frontmatter, LinkML schema, links, SHA-256, `.claims/`, and `AGENTS.md` budget (`--file` for <150 ms single-node checks) | None |
| `engram ingress` | Enforce `allowlist.yaml`, redact PII/secrets, strip smuggling, and nonce-wrap inputs | None |
| `engram write-gate` | Enforce 5-stage promotion checks, trust monotonicity, and fail-closed 4-eyes review | None |
| `engram egress` | Code-enforced `tenant`/`acl` filtering, read-time nonces, and `--high-stakes` consensus | Optional `qmd` / Neo4j |
| `engram dream` | Evidence-anchored offline consolidation, link repair, and Mapmaker size budgets | Git (for worktrees) |
| `engram error-book` | Manage the `Discover -> Attribute -> Constrain -> Inject -> Verify & Close` loop | None |
| `engram attest` | Record and verify OKF v0.2 `Attested Computation` runtime receipts | None |
| `engram resolve` | Three-band entity resolution (`MERGE`, `SAME_AS`, `DIFFERENT_FROM`) | Optional Neo4j |
| `engram consolidate` | Run isolated Git worktree consolidation with single-writer partitioning | Git |
| `engram merge-queue` | Atomic serialized worktree integration with `validate` + `write-gate --ci` | Git |
| `engram export-catalog` | Export verified `stable` OKF v0.2 nodes into a portable JSON catalog bundle | None |
| `engram compile-schema` | Compile `schema/engram.yaml` (LinkML) to JSON Schema and SHACL (`--check` for CI) | None |
| `engram bench` | Compare `engram` against `grep` and Decomposition-RAG over `golden_tasks.yaml` | None |
| `engram reindex` | Cross-platform refresh of disposable `qmd` and Neo4j projections | `qmd` / Neo4j |
| `engram sync-graph` | Idempotent zero-LLM Markdown-to-Neo4j graph projection sync | Neo4j |
| `engram query` | Bounded Neo4j traversal (`expand`, `path`, `as-of`, `analytics`) | Neo4j |
| `engram hook` | Unified `pre-write`, `post-write`, and `compact` handler for agent runtimes | None |
| `engram integrate` | Opt-in, non-destructive installer for OpenCode, Claude Code, and Antigravity | None |
| `engram mcp` | Optional read-only stdio MCP server wrapping `engram query` | Neo4j |

---

## Agent Integration

Wire `engram` into **OpenCode**, **Claude Code**, or **Google Antigravity** with the opt-in, non-destructive installer (preview changes first with `--dry-run`):

```bash
engram integrate opencode --dry-run
engram integrate claude --scope project
engram integrate antigravity --scope project
engram integrate all --scope project --with-git-hook
```

| Layer / Platform | Installed Artifacts | Behavior |
| :--- | :--- | :--- |
| **Shared Core** ([`integrations/common/`](integrations/common/)) | `AGENTS.snippet.md` (<=15 lines), 4 skills (`engram`, `engram-ingest`, `engram-validate`, `engram-dream`), `post-commit` hook | Behavioral routing, 5-route retrieval, detached background reindex |
| **OpenCode** ([`integrations/opencode/`](integrations/opencode/)) | `/engram/ingest`, `/engram/validate`, `/engram/dream` (`subagent: true`), `plugins/engram.js`, `opencode.example.jsonc` | Enforces `_sources/`/`_archive/` immutability; reuses `.claude/skills/` to avoid duplicate skill collisions |
| **Claude Code** ([`integrations/claude-code/`](integrations/claude-code/)) | `settings.json` (`PreToolUse`, `PostToolUse`, `SessionStart` `compact`), 2-line `CLAUDE.md` pointer, `mcp.example.json` | Exits `2` on immutable-zone blocks; sets `disable-model-invocation: true` on `engram-ingest` and `engram-dream` |
| **Google Antigravity** ([`integrations/antigravity/`](integrations/antigravity/)) | `.agents/rules/engram.md` (`trigger: glob`), `.agents/hooks.json` (`write_file\|edit_file`), `mcp_config.example.json` | Emits `{"decision": "terminate", ...}` on immutable-zone writes; gracefully no-ops if `engram` is absent |
| **GitHub Actions** ([`integrations/github-actions/`](integrations/github-actions/engram-ci.yml)) | `engram-ci.yml` | Runs `engram validate`, `engram attest verify`, and `engram export-catalog --dry-run` |

> [!NOTE]
> `engram integrate` never clobbers existing `AGENTS.md`, `CLAUDE.md`, `.claude/settings.json`, or `.agents/hooks.json`—it merges JSON hook entries idempotently or writes `.example` files alongside instructions.

---

## External Projections

Core workflows run locally with no external services. When your corpus grows beyond direct file scanning (~300–500+ nodes) or requires multi-hop / point-in-time graph queries:

- **Hybrid Search (`qmd`, Node.js >= 22):**

  ```bash
  npm install -g @tobilu/qmd
  ```

- **Bi-Temporal Graph Queries (Neo4j 5 via Docker):**

  ```bash
  docker compose up -d
  engram sync-graph --root examples/demo-vault
  engram query analytics
  ```

If `qmd` or Neo4j is unavailable, `engram` prints an actionable setup hint and keeps canonical Markdown intact.

---

## When to Use

**Use `engram` when:**

- Agents answer recurring multi-hop or cross-document synthesis questions over weeks or months.
- You need auditable claim provenance (`.claims/` span hashes), explicit `> CONFLICT:` tracking, and bi-temporal decision history (`valid_from` / `valid_to`).
- Untrusted inputs or multi-tenant ACL boundaries require deterministic code gates (`ingress`, `write-gate`, `egress`) rather than prompt-only rules.

**Do NOT use `engram` when:**

- Native `grep` already solves single-fact lookups directly against source code.
- Data is ephemeral chat state, high-frequency append-only logs, or fast-changing source code where a second Markdown copy would rot.
- You need sub-millisecond row-level OLTP transactions (use a relational database).
