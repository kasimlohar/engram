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

engram is a memory store for AI agents that lives in a Git repository. Your agent writes what it learns as Markdown notes, and every fact in a note cites the exact lines of the document it came from. Before a note is accepted, engram checks those citations, the trust level of the sources, and a review by a second model, in code rather than in the prompt.

It is built for teams whose agents answer questions over internal documents such as specs, RFCs and decision records, where every answer has to be traceable. Use engram to:

- Keep agent memory as plain Markdown that you can read, diff and review like code.
- Trace every fact to the exact lines of its source document, and catch any fact whose cited lines no longer match.
- Reject unreviewed or poisoned writes with checks in code, not prompt rules.
- Keep teams or customers apart: every read is checked against the caller's tenant and roles.
- Store and check memory with no database or service; search and graph views are optional add-ons.

## Installation

Requires **Python 3.11+**. The package is named `engram-kg`; the command and import name are `engram`:

```bash
pip install engram-kg
# or, as a global CLI:
uv tool install engram-kg
```

> [!NOTE]
> An unrelated PyPI package named `engram` also installs an `engram` import package. Do not install both into the same environment.

To install from source, set up the optional search and graph services, or fix `PATH` problems, see the [Setup Guide](SETUP.md).

## Quickstart

### Start a new Vault

Works right after `pip install`; no clone needed:

<!-- readme-test: init -->

```bash
engram init ./my-vault
engram validate --root ./my-vault
```

### Explore the demo Vault

The repository includes a synthetic 13-note demo Vault in [`examples/demo-vault/`](examples/demo-vault/), with domain MOCs, bi-temporal decisions, an intentional Conflict, `.claims/` sidecars, a quarantined sample, an Error Book entry, and an Attestation. Clone the repository first, then run the commands from its root:

```bash
git clone https://github.com/kasimlohar/engram.git
cd engram
```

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

The benchmark is a 10-question smoke test on the synthetic demo Vault, not a general result. `acc` is fact recall in the retrieved text and `cite` is the share of Claims whose span hash still matches its Source; see [Reading `bench` output](docs/cli.md#reading-bench-output).

## Connect your agent

You do not write notes by hand. Once connected, your agent ingests documents and drafts notes with the skills that `engram integrate` installs, and engram's checks decide what is accepted. The command adds those skills, hooks and an `AGENTS.md` snippet to your project. It never overwrites your own files, and `--dry-run` shows every change first:

```bash
engram integrate claude --scope project        # Claude Code
engram integrate opencode --scope project      # OpenCode
engram integrate antigravity --scope project   # Google Antigravity
engram integrate all --scope project --with-git-hook
```

What each integration installs is in [Agent integrations](docs/integrations.md).

## How it works

engram uses a few terms of its own, defined in full in the [Glossary](GLOSSARY.md):

| Term | Meaning |
| :--- | :--- |
| **Vault** | The Git directory that holds an agent's memory. |
| **Source** | An original document, stored unchanged and pinned by its SHA-256 hash. |
| **Node** | A Markdown note about one concept, entity, decision or topic map, written in the [OKF v0.2](templates/schema/engram.yaml) format. |
| **Claim** | One statement in a Node, tied to a line range of a Source by a hash in the Node's `.claims/` sidecar file. |
| **Gate** | A check in code: **Ingress** on input, the **Write Gate** before a Node is accepted, **Egress** on every read. |
| **Projection** | A search index or graph database built from the Vault. Optional, disposable and never the source of truth. |

New input enters through Ingress, which redacts secrets and stores it as a Source. A Node enters the canonical `wiki/` folder only after the Write Gate re-checks each Claim's hash, the trust level of its Sources, and a second model's review, and anything that fails goes to `_quarantine/`. Agents read through Egress, which checks tenant and roles before any text reaches their context window.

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

All 20 commands are listed in the [CLI reference](docs/cli.md), and the data flow and Vault layout are in [Architecture](docs/architecture.md).

## Why engram

Most agent memory systems have an LLM extract facts and save them straight into a database. In engram, your agent still writes the notes, but nothing is saved until checks in code have traced it to a source and a second model has reviewed it.

| | **engram** | Vector memory (for example mem0) | Temporal graph (for example Graphiti) | Markdown notes (for example Basic Memory) |
| :--- | :--- | :--- | :--- | :--- |
| Where memory lives | Markdown files in Git | Vector store | Graph database | Markdown files |
| Where a fact came from | A hash of the exact Source lines | Change history, but no source lines | Each fact links to the episode it came from | Not tracked |
| What decides a write | Your agent writes; code checks citations, trust and a second model's review | An LLM chooses add, update or delete | An LLM extracts and deduplicates | The agent writes directly |
| Who can read what | Tenant and roles, checked in code | User, agent or run ID | Group ID | Project |
| What you run | Two different models (writer and reviewer); no database | An LLM and a vector store | An LLM and a graph database | No database |

**Use engram when** agents answer recurring questions that span several documents over weeks or months, you need to show where each answer came from and track conflicts and decision history, or untrusted input and multiple tenants need checks that a prompt can't talk its way past.

**Use something simpler when** `grep` already answers single-fact lookups in your code, the data is short-lived chat state or high-volume logs, or the source changes so fast that a second Markdown copy would go stale. For the quickest drop-in personal memory, a vector memory library is easier to start with. The full reasoning, with citations, is in [Why engram](docs/why-engram.md).

## Compatibility

engram is Beta (0.x). The **stable contract** is the on-disk format: the Vault layout, Node frontmatter, and the `.claims/` sidecar schema. Any change to it is called out in the [Changelog](CHANGELOG.md) with migration steps. CLI flags, command output, and Python internals may change in any minor release before 1.0, and commands marked *(experimental)* may change the most.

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

Prompt rules alone are not a security boundary, so engram enforces its rules in code at Ingress, the Write Gate and Egress. The [Security Policy](SECURITY.md) covers the threat model and how to report a vulnerability privately.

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
