<div align="center">

# engram

**Memory for AI agents that you can audit: cited Markdown in Git, checked by code at every write and read.**

[![Supported Python versions: 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776AB?style=flat-square&logo=python&logoColor=white)](https://www.python.org/)
[![Open Knowledge Format v0.2](https://img.shields.io/badge/OKF-v0.2-0f766e?style=flat-square)](templates/schema/engram.yaml)
[![PyPI version](https://img.shields.io/pypi/v/engram-kg?style=flat-square&color=0f766e)](https://pypi.org/project/engram-kg/)
[![PyPI downloads](https://img.shields.io/pypi/dm/engram-kg?style=flat-square&label=downloads)](https://pypi.org/project/engram-kg/)
[![CI status](https://img.shields.io/github/actions/workflow/status/kasimlohar/engram/ci.yml?style=flat-square&label=CI)](https://github.com/kasimlohar/engram/actions/workflows/ci.yml)
[![License: Apache-2.0](https://img.shields.io/badge/License-Apache_2.0-blue?style=flat-square)](LICENSE)

<img src="assets/demo.gif" alt="engram CLI demo running validate, attest verify, and the grep benchmark on the demo vault." width="860" />

</div>

`engram` keeps agent memory as compiled, cited knowledge instead of chunks re-retrieved at query time. Immutable **Sources** are kept in Git and compiled into [OKF v0.2](templates/schema/engram.yaml) Markdown **Nodes**. Use engram to:

- Give agents long-term memory as plain Markdown that you can read, diff, and review like code.
- Trace every **Claim** to the exact lines of its Source with a SHA-256 span hash, and catch Claims that go stale.
- Stop poisoned or unreviewed writes with deterministic code **Gates**, not prompt rules.
- Keep tenants apart: every read is checked against tenant and ACL roles before text reaches an agent.
- Run with no services and no third-party Python runtime dependencies; search and graph are optional.

> [!IMPORTANT]
> Git-tracked Markdown is always the source of truth. Search indexes and graph databases are disposable **Projections**, never authoritative.

## Why engram

Most agent memory systems have an LLM extract facts at write time and store them in a database you query later. engram instead keeps memory as reviewed Markdown in Git and checks every write and read in code.

| | **engram** | Vector memory (for example mem0) | Temporal graph (for example Graphiti) | Markdown notes (for example Basic Memory) |
| :--- | :--- | :--- | :--- | :--- |
| Source of truth | Markdown Nodes in Git | Vector store | Graph database | Markdown files |
| Where a fact came from | Claim-level SHA-256 span hash into an immutable Source | Memory history, no source span | Each fact links to the episode it came from | Not tracked |
| What decides a write | Deterministic code Gates, with fail-closed review | An LLM chooses add, update or delete | An LLM extracts and deduplicates | The agent writes directly |
| Read scoping | Tenant and ACL roles, enforced in code | User, agent or run ID | Group ID | Project |
| Services needed | None (search and graph Projections are optional) | An LLM and a vector store | An LLM and a graph database | None |

Pick engram when answers have to be auditable and memory has to survive untrusted input. If you want the quickest drop-in personal memory, a vector memory library is simpler. See [When to use](#when-to-use) and [Why engram](docs/why-engram.md) for the full rationale.

## How it works

A **Vault** is a Git directory of Markdown Nodes. External input enters through **Ingress**, which redacts secrets and stores it as an immutable Source. Every write into the canonical `wiki/` passes the **Write Gate**, which re-checks each Claim's hash in `.claims/` and quarantines what fails. Agents read through **Egress**, which enforces tenant and ACL access before any text reaches their context window.

| Command | Purpose | External Deps |
| :--- | :--- | :--- |
| `engram init` | Scaffold a complete Vault from [`templates/`](templates/) | None |
| `engram validate` | Check frontmatter, schema, links, SHA-256 spans, and the `AGENTS.md` budget (`--file` for one Node in under 150 ms) | None |
| `engram ingress` | Allowlist, redact PII/secrets, strip smuggling, and nonce-wrap inputs | None |
| `engram write-gate` | 5-stage Promotion checks, Trust Tier monotonicity, and fail-closed 4-eyes review | None |
| `engram egress` | Tenant/ACL filtering, read-time nonces, and a `--high-stakes` Consensus Check | Optional `qmd` / Neo4j |
| `engram integrate` | Opt-in, non-destructive installer for OpenCode, Claude Code, and Antigravity | None |

### What memory looks like

A Node is Markdown with frontmatter, and each Claim in its `.claims/` sidecar points at a hashed span of a Source. Trimmed from the [demo Vault](examples/demo-vault/wiki/entities/aurora-gateway.md):

```markdown
---
type: Entity
title: "Aurora Gateway"
status: stable
trust_tier: trusted
tenant: default
acl:
  - engram-reader
  - engram-editor
  - engram-admin
sources:
  - id: rfc014
    resource: /_sources/2026-01-10-aurora-architecture-rfc.md
    sha256: 73c3a3f7841856c98d7f4f34c09f721495c6b5be03037323070b6d2d8d57383d
---

# Aurora Gateway

Every external tenant request enters through Aurora Gateway, which enforces per-tenant
quotas, idempotency keys, and request signing before forwarding traffic to internal
gRPC backends.[^rfc014]
```

```json
{
  "id": "claim-aurora-ingress-role",
  "source_id": "rfc014",
  "span": "/_sources/2026-01-10-aurora-architecture-rfc.md#L8-L11",
  "span_sha256": "ae17e792eaa3a1f024b841b02b395621ef68d14eae62d64be75009195e0d6d83",
  "status": "valid"
}
```

If the Source lines change, the hash no longer matches and `engram validate` reports the Claim as stale.

All 20 commands are listed in the [CLI reference](docs/cli.md). The data flow, Vault layout, and a sample Node are in [Architecture](docs/architecture.md).

## Installation

Requires **Python 3.11+**. The distribution is named `engram-kg`; the import name and CLI are `engram`:

```bash
pip install engram-kg
# or, as a global CLI:
uv tool install engram-kg
```

> [!NOTE]
> The unrelated PyPI package named `engram` also installs an `engram` import package. Do not install both into the same environment.

To install from source, configure the optional `qmd` and Neo4j Projections, or fix `PATH` problems, see the [Setup Guide](SETUP.md).

### Compatibility

engram is Beta (0.x). The **stable contract** is the on-disk format: the Vault layout, Node frontmatter, and the `.claims/` sidecar schema. Any change to it is called out in the [Changelog](CHANGELOG.md) with migration steps. CLI flags, command output, and Python internals may change in any minor release before 1.0, and commands marked *(experimental)* may change the most.

## Quickstart

### Start a new Vault

Works right after `pip install`; no clone needed:

<!-- readme-test: init -->

```bash
engram init ./my-vault
engram validate --root ./my-vault
```

### Explore the demo Vault

The repository ships a synthetic 13-Node demo Vault in [`examples/demo-vault/`](examples/demo-vault/), with domain MOCs, bi-temporal decisions, an intentional Conflict, `.claims/` sidecars, a quarantined sample, an Error Book entry, and an Attestation. These commands need a clone; run them from the repository root:

<!-- readme-test: demo -->

```bash
# 1. Validate schema, links, .claims/ span hashes, open Conflicts, and the AGENTS.md budget
engram validate --root examples/demo-vault

# 2. Fast single-Node check, as used by agent post-write hooks
engram validate --file examples/demo-vault/wiki/entities/aurora-gateway.md

# 3. (experimental) Verify the demo's OKF v0.2 Attested Computation receipt
engram attest --root examples/demo-vault verify

# 4. Read a Canonical Node through Egress tenant/ACL checks and nonce delimiters
engram egress --root examples/demo-vault read wiki/entities/aurora-gateway.md --tenant default --roles engram-reader

# 5. (experimental) Compare engram's accuracy, citations, and token use against grep
engram bench --root examples/demo-vault --baseline grep --dry-run
```

Sample output from steps 1 and 5:

<!-- readme-test: demo-output -->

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
  engram_stack           acc=0.950 cite=1.000 lat=17.11ms tok=5299 ({'single_fact': 0.9, 'multi_hop': 1.0, 'contradiction_temporal': 1.0})
  baseline_grep          acc=0.883 cite=0.000 lat=0.04ms tok=6096 ({'single_fact': 0.9, 'multi_hop': 0.8334, 'contradiction_temporal': 0.8889})
```

`acc` is fact recall in the retrieved text and `cite` is the share of Claims whose span hash still matches its Source; see [Reading `bench` output](docs/cli.md#reading-bench-output).

## Connect your agent

`engram integrate` adds skills, hooks and an `AGENTS.md` snippet to your agent's project. It never overwrites your own files, and `--dry-run` shows every change first:

```bash
engram integrate claude --scope project        # Claude Code
engram integrate opencode --scope project      # OpenCode
engram integrate antigravity --scope project   # Google Antigravity
engram integrate all --scope project --with-git-hook
```

What each integration installs is in [Agent integrations](docs/integrations.md).

## When to use

**Use engram when:**

- Agents answer recurring multi-hop or cross-document synthesis questions over weeks or months.
- You need auditable Claim provenance (`.claims/` span hashes), explicit Conflict tracking, and bi-temporal decision history (`valid_from` / `valid_to`).
- Untrusted inputs or multi-tenant ACL boundaries need deterministic code Gates rather than prompt-only rules.

**Do not use engram when:**

- Native `grep` already answers single-fact lookups directly against source code.
- Data is ephemeral chat state, high-frequency append-only logs, or fast-changing source code where a second Markdown copy would rot.
- You need sub-millisecond row-level OLTP transactions (use a relational database).

## Documentation

- [Setup Guide](SETUP.md): platform-specific install, optional services, and troubleshooting.
- [Architecture](docs/architecture.md): data flow, Vault layout, a sample Node, and external Projections.
- [CLI reference](docs/cli.md): all 20 commands and their stability labels.
- [Agent integrations](docs/integrations.md): what `engram integrate` installs for each agent runtime.
- [Why engram](docs/why-engram.md): the design rationale, with verified citations.
- [Glossary](GLOSSARY.md): the project's domain vocabulary.
- [Architecture decision records](docs/adr/): significant design decisions.
- [Changelog](CHANGELOG.md): release notes and migration steps.

## Security

Prompt rules alone are not security boundaries. engram enforces them in code at **Ingress** (allowlists, PII/secret redaction, smuggling stripping), the **Write Gate** (fail-closed 4-eyes review and Trust Tier monotonicity), and **Egress** (tenant/ACL checks and the Consensus Check). The [Security Policy](SECURITY.md) covers the threat model and private vulnerability reporting.

## Contributing

Bug reports, ideas and pull requests are welcome. Please read the [Code of Conduct](CODE_OF_CONDUCT.md), and use the issue templates when you [open an issue](https://github.com/kasimlohar/engram/issues/new/choose).

The tests mock Neo4j and need no Docker or API keys:

```bash
pip install -e . pytest
pytest
```

With `uv`: `uv sync`, then `uv run pytest`. See the [Contributing Guide](CONTRIBUTING.md) for the checks to run before opening a pull request.

## Citation

If you use engram in research or writing, cite it with the metadata in [`CITATION.cff`](CITATION.cff), or use **Cite this repository** on the GitHub page.

## License

Licensed under the [Apache License 2.0](LICENSE).
