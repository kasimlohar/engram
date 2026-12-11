<div align="center">

# engram

**Agent-maintained Markdown knowledge graph in Git, with deterministic validation, security gates, and hybrid search.**

[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776AB?style=flat-square&logo=python&logoColor=white)](https://www.python.org/)
[![OKF v0.2](https://img.shields.io/badge/OKF-v0.2-0f766e?style=flat-square)](templates/schema/engram.yaml)
[![CI](https://img.shields.io/github/actions/workflow/status/kasimlohar/engram/ci.yml?style=flat-square&label=CI)](.github/workflows/ci.yml)
[![License: Apache-2.0](https://img.shields.io/badge/License-Apache_2.0-blue?style=flat-square)](LICENSE)

[Overview](#overview) • [Setup](SETUP.md) • [Quickstart](#quickstart) • [CLI Reference](#cli-reference) • [Agent Integration](#agent-integration) • [External Projections](#external-projections) • [When to Use](#when-to-use) • [Security](SECURITY.md)

<img src="assets/demo.gif" alt="engram CLI demo running validate, attest verify, and grep benchmark on examples/demo-vault" width="860" />

</div>

`engram` shifts agent memory from stateless query-time chunking to **compilation-first synthesis**. Raw evidence is preserved immutably in Git, compiled into atomic [OKF v0.2](templates/schema/engram.yaml) Markdown nodes with SHA-256 claim-span hashes, and guarded by deterministic Ingress, Write, and Egress gates—with zero third-party Python runtime dependencies (`dependencies = []` in `pyproject.toml`).

> [!IMPORTANT]
> Git-tracked Markdown is always the canonical source of truth. Derived `qmd` hybrid search indexes and Neo4j graph projections are disposable caches and never authoritative.

---

## Overview

Plain Markdown wikis break down in production along predictable failure modes: silent claim staleness beneath code changes, unconstrained traversal multiplying query tokens, concurrent-write collisions, instruction bloat, and persistent memory-poisoning attacks (such as query-only MINJA injections).

`engram` addresses those gaps in code rather than relying on prompt rules alone:

```text
External Inputs
  │
  ▼
engram ingress          allowlist, PII/secret redaction, obfuscation strip
  │
  ▼
_sources/               immutable SHA-256 raw evidence + .ingress/ receipts
  │
  ▼
engram write-gate       5-stage check: flags, SHA-256/.claims/, trust_tier,
  │                     fail-closed 4-eyes review, conflict escalation
  ├──(reject)──▶ _quarantine/
  │
  ▼ (pass)
wiki/ + .claims/        canonical OKF v0.2 Markdown + line-span hashes
  │
  ├──▶ qmd              disposable hybrid search index
  ├──▶ Neo4j            disposable bi-temporal graph projection
  ├──▶ dream / merge-queue   isolated Git worktree consolidation
  │
  ▼
engram egress           code-enforced tenant/ACL RBAC, read-time nonces,
                        --high-stakes A-MemGuard consensus, OKF v0.2 receipts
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
  <sub><em>Optional: because every node is plain Git Markdown using standard bundle-relative links, any vault opens natively in Obsidian (<code>wiki/</code> in teal, <code>_sources/</code> in amber, <code>research/</code> in purple, isolated <code>_quarantine/</code> in red).</em></sub>
</p>

### What a Node Looks Like

Excerpt from [`examples/demo-vault/wiki/concepts/cache-invalidation-strategy.md`](examples/demo-vault/wiki/concepts/cache-invalidation-strategy.md):

```markdown
---
type: Concept
title: "Cache invalidation strategy"
status: stable
# ... (generated, verified, trust_tier, tenant, acl, stale_after)
sources:
  - id: rfc014
    resource: /_sources/2026-01-10-aurora-architecture-rfc.md
    sha256: 73c3a3f7841856c98d7f4f34c09f721495c6b5be03037323070b6d2d8d57383d
---

# Cache invalidation strategy

Routing policy tables in [/wiki/entities/aurora-gateway.md](/wiki/entities/aurora-gateway.md)
require bounded staleness without triggering pub/sub fanout storms.[^rfc014][^aud029]

> CONFLICT: RFC-014 Section 3 mandates deterministic 300-second TTL-only expiration to avoid
> multi-zone pub/sub fanout storms, whereas AUD-029 Section 2 recommends event-driven Redis
> Pub/Sub invalidation with a 15-second fallback TTL because 300-second TTL leaves revoked
> tenant API keys active for up to 5 minutes.

[^rfc014]: [Aurora API Gateway Architecture RFC (RFC-014)](/_sources/2026-01-10-aurora-architecture-rfc.md)
```

Each claim is anchored by a deterministic SHA-256 span hash in [`.claims/concepts/cache-invalidation-strategy.json`](examples/demo-vault/.claims/concepts/cache-invalidation-strategy.json):

```json
{
  "id": "claim-rfc014-ttl",
  "span": "/_sources/2026-01-10-aurora-architecture-rfc.md#L19-L20",
  "span_sha256": "17691c295eed4b87216a4774b5c966693796e10a5e4d01ae3badf098ec58997d",
  "status": "valid"
}
```

---

## Installation

Requires **Python 3.11+**. All core validation, security gates, dreaming, Error Book, attestation, catalog export, integration hooks, and local benchmark commands ship in one package with zero third-party Python runtime dependencies (`pytest>=8.0` is an optional `dev` dependency).

```bash
git clone https://github.com/kasimlohar/engram.git && cd engram
pip install -e .
```

Or with `uv`:

```bash
git clone https://github.com/kasimlohar/engram.git && cd engram
uv sync
```

For full platform-specific installation (Windows PowerShell, macOS/Linux, global `PATH` setup, optional `qmd`/Neo4j configuration, and troubleshooting), see [`SETUP.md`](SETUP.md).

---

## Quickstart

The repository ships a synthetic 13-node knowledge graph in [`examples/demo-vault/`](examples/demo-vault/) showcasing domain MOCs, bi-temporal decisions, an intentional `> CONFLICT:` callout, `.claims/` sidecars, a quarantined sample, an Error Book entry, and an `Attested Computation` receipt.

Run these commands from the repository root:

```bash
# 1. Verify schema, bundle links, .claims/ SHA-256 spans, open conflicts, and AGENTS budget
engram validate --root examples/demo-vault

# 2. Fast single-node check (<150 ms) used by agent post-write hooks
engram validate --file examples/demo-vault/wiki/entities/aurora-gateway.md

# 3. Verify OKF v0.2 runtime Attested Computation receipt
engram attest --root examples/demo-vault verify

# 4. Read a canonical node through code-enforced tenant/ACL RBAC and nonce delimiters
engram egress --root examples/demo-vault read /wiki/entities/aurora-gateway.md --tenant default --roles engram-reader

# 5. Compare engram accuracy, citation alignment, and token usage against grep
engram bench --root examples/demo-vault --baseline grep --dry-run
```

Sample output (`validate` and `bench`):

```text
WARN  wiki/concepts/cache-invalidation-strategy.md: open CONFLICT at line 34: RFC-014 Section 3 mandates deterministic 300-second TTL-only expiration to avoid
WARN  wiki/concepts/token-bucket-rate-limiting.md: missing .claims/ sidecar
WARN  wiki/decisions/0001-adopt-token-bucket-limits.md: missing .claims/ sidecar
engram validation: 13 node(s), 15 link document(s), 36 bundle link(s), 21 typed edge(s), 15 source reference(s)
engram claims: 10 sidecar(s), 13 claim(s), 0 stale claim(s)
engram hygiene: 0 orphan(s), 0 duplicate group(s), 1 open conflict(s)
engram agents: 37/150 instructions (18 rule block(s))
PASS: 0 errors, 3 warning(s)
engram benchmark (10 tasks, baseline=grep, staleness=0.0, compile+dream=1028 tok, break_even=12.9 queries):
  engram_stack           acc=0.950 cite=1.000 lat=45.02ms tok=5299 ({'single_fact': 0.9, 'multi_hop': 1.0, 'contradiction_temporal': 1.0})
  baseline_grep          acc=0.883 cite=0.000 lat=0.05ms tok=6096 ({'single_fact': 0.9, 'multi_hop': 0.8334, 'contradiction_temporal': 0.8889})
```

In the `bench` output, `acc` and `cite` are averages over the tasks.

- `acc` measures fact recall in the retrieved text. It is the share of a task's `expected_facts` strings that appear in that text. No model answer is scored.
- `cite` is the share of a task's checked claims whose recorded hash equals the SHA-256 of the source span. The claims come from the `.claims/` sidecar files of the returned pages. The `grep` and Decomposition-RAG baselines do not check claims, so their `cite` is always 0.000.

> [!TIP]
> Pass `--high-stakes` to `engram egress read|search|graph` to enable 3-path parallel `A-MemGuard` consensus checking for dormant injection payloads before recalled text enters an agent context window.

Initialize a new standalone vault in any directory (cross-platform):

```bash
engram init ./my-vault
engram validate --root ./my-vault
```

---

## CLI Reference

Core daily commands:

| Command | Purpose | External Deps |
| :--- | :--- | :--- |
| `engram init` | Scaffold a complete vault from [`templates/`](templates/) | None |
| `engram validate` | Validate frontmatter, LinkML schema, links, SHA-256, `.claims/`, and `AGENTS.md` budget (`--file` for <150 ms single-node checks) | None |
| `engram ingress` | Enforce `allowlist.yaml`, redact PII/secrets, strip smuggling, and nonce-wrap inputs | None |
| `engram write-gate` | Enforce 5-stage promotion checks, trust monotonicity, and fail-closed 4-eyes review | None |
| `engram egress` | Code-enforced `tenant`/`acl` filtering, read-time nonces, and `--high-stakes` consensus | Optional `qmd` / Neo4j |
| `engram integrate` | Opt-in, non-destructive installer for OpenCode, Claude Code, and Antigravity | None |

<details>
<summary>Full CLI reference (20 commands)</summary>

<p><strong>Core Vault</strong></p>

| Command | Purpose | External Deps |
| :--- | :--- | :--- |
| `engram init` | Scaffold a complete vault from [`templates/`](templates/) | None |
| `engram validate` | Validate frontmatter, LinkML schema, links, SHA-256, `.claims/`, and `AGENTS.md` budget | None |
| `engram compile-schema` | Compile `schema/engram.yaml` (LinkML) to JSON Schema and SHACL (`--check` for CI) | None |
| `engram export-catalog` | Export verified `stable` OKF v0.2 nodes into a portable JSON catalog bundle | None |

<p><strong>Security Gates</strong></p>

| Command | Purpose | External Deps |
| :--- | :--- | :--- |
| `engram ingress` | Enforce `allowlist.yaml`, redact PII/secrets, strip smuggling, and nonce-wrap inputs | None |
| `engram write-gate` | Enforce 5-stage promotion checks, trust monotonicity, and fail-closed 4-eyes review | None |
| `engram egress` | Code-enforced `tenant`/`acl` filtering, read-time nonces, and `--high-stakes` consensus | Optional `qmd` / Neo4j |
| `engram attest` | Record and verify OKF v0.2 `Attested Computation` runtime receipts | None |

<p><strong>Maintenance & Evals</strong></p>

| Command | Purpose | External Deps |
| :--- | :--- | :--- |
| `engram dream` | Evidence-anchored offline consolidation, link repair, and Mapmaker size budgets | Git (for worktrees) |
| `engram error-book` | Manage the `Discover -> Attribute -> Constrain -> Inject -> Verify & Close` loop | None |
| `engram resolve` | Three-band entity resolution (`MERGE`, `SAME_AS`, `DIFFERENT_FROM`) | Optional Neo4j |
| `engram consolidate` | Run isolated Git worktree consolidation with single-writer partitioning | Git |
| `engram merge-queue` | Atomic serialized worktree integration with `validate` + `write-gate --ci` | Git |
| `engram bench` | Compare `engram` against `grep` and Decomposition-RAG over `golden_tasks.yaml` | None |

<p><strong>Projections & Integrations</strong></p>

| Command | Purpose | External Deps |
| :--- | :--- | :--- |
| `engram reindex` | Cross-platform refresh of disposable `qmd` and Neo4j projections | `qmd` / Neo4j |
| `engram sync-graph` | Idempotent zero-LLM Markdown-to-Neo4j graph projection sync | Neo4j |
| `engram query` | Bounded Neo4j traversal (`expand`, `path`, `as-of`, `analytics`) | Neo4j |
| `engram hook` | Unified `pre-write`, `post-write`, and `compact` handler for agent runtimes | None |
| `engram integrate` | Opt-in, non-destructive installer for OpenCode, Claude Code, and Antigravity | None |
| `engram mcp` | Optional read-only stdio MCP server wrapping `engram query` | Neo4j |

</details>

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
  engram reindex --root examples/demo-vault --skip-neo4j
  ```

- **Bi-Temporal Graph Queries (Neo4j 5 via Docker):**

  ```bash
  docker compose up -d
  engram sync-graph --root examples/demo-vault
  engram query analytics
  ```

See [`SETUP.md`](SETUP.md#4-optional-services-setup) for `qmd mcp --http --daemon` setup (to avoid cold-start delays) and Neo4j `.env` configuration. If `qmd` or Neo4j is unavailable, `engram` prints an actionable setup hint and keeps canonical Markdown intact.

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

---

## Security

Prompt rules alone are not security boundaries. `engram` enforces untrusted-input allowlists, PII/secret redaction, and smuggling stripping in `engram ingress`, fail-closed 4-eyes checks and trust monotonicity in `engram write-gate`, and tenant/ACL RBAC plus `--high-stakes` `A-MemGuard` parallel consensus in `engram egress`. See [`SECURITY.md`](SECURITY.md) for the threat model and private vulnerability disclosure.

---

## Development & Contributing

All unit and security regression tests mock Neo4j and run locally without Docker or API keys:

```bash
pip install -e . pytest
pytest -v
```

*(With `uv`: `uv sync` then `uv run pytest -v`.)* See [`CONTRIBUTING.md`](CONTRIBUTING.md) for PR verification checks, [`SETUP.md`](SETUP.md) for environment troubleshooting, and [`CHANGELOG.md`](CHANGELOG.md) for release notes.

---

## References

- **Open Knowledge Format (OKF v0.2):** Provenance frontmatter, footnote claim attribution, `stale_after` expiration, and `Attested Computation` runtime receipts ([`templates/schema/engram.yaml`](templates/schema/engram.yaml)).
- **LLM Wiki pattern:** Compilation-first Markdown synthesis separating immutable raw sources from compiled domain wikis.
- **Source-span verification (`.claims/`):** Deterministic `#Lstart-Lend` SHA-256 sidecars preventing silent claim drift beneath source edits.
- **A-MemGuard consensus defense:** Multi-path parallel recall checking guarding against query-conditioned dormant memory poisoning (e.g., MINJA).

---

## License

Licensed under the [Apache License 2.0](LICENSE).
