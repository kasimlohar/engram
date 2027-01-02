# engram CLI reference

All 20 `engram` commands, grouped by job. Run `engram <command> --help` for every flag. Terms in **bold** are defined in [GLOSSARY.md](../GLOSSARY.md).

Commands marked *(experimental)* work and are tested, but their flags, output, and on-disk records may change in any minor release before 1.0. A test checks this page against the CLI, so the list and its labels stay current.

## Core Vault

| Command | Purpose | External Deps |
| :--- | :--- | :--- |
| `engram init` | Scaffold a complete **Vault** from [`templates/`](../templates/) | None |
| `engram validate` | **Validation** of frontmatter, LinkML schema, links, SHA-256, `.claims/`, and the `AGENTS.md` budget (`--file` for a single Node in under 150 ms) | None |
| `engram compile-schema` | Compile `schema/engram.yaml` (LinkML) to JSON Schema and SHACL (`--check` for CI) | None |
| `engram export-catalog` | Export verified `stable` OKF v0.2 Nodes into a portable JSON catalog bundle | None |

## Security Gates

| Command | Purpose | External Deps |
| :--- | :--- | :--- |
| `engram ingress` | **Ingress**: enforce `allowlist.yaml`, redact PII/secrets, strip smuggling, and nonce-wrap inputs | None |
| `engram write-gate` | **Write Gate**: 5-stage Promotion checks, Trust Tier monotonicity, and fail-closed 4-eyes review | None |
| `engram egress` | **Egress**: code-enforced Tenant/ACL filtering, read-time nonces, and a `--high-stakes` **Consensus Check** | Optional `qmd` / Neo4j |
| `engram attest` *(experimental)* | Record and verify **Attestations** (OKF v0.2 `Attested Computation` receipts) | None |

## Maintenance & Evals

| Command | Purpose | External Deps |
| :--- | :--- | :--- |
| `engram dream` *(experimental)* | **Dreaming**: Claim-anchored offline synthesis, Link repair, and **Size Budget** enforcement | Git (for worktrees) |
| `engram error-book` *(experimental)* | Manage the **Error Book** loop: discovery, attribution, constraint, injection, and closure | None |
| `engram resolve` | Three-band **Entity Resolution**: **Absorption** (`MERGE`), `SAME_AS`, and `DIFFERENT_FROM` | Optional Neo4j |
| `engram consolidate` *(experimental)* | Run **Consolidation** in an isolated Git worktree with single-writer partitioning | Git |
| `engram merge-queue` *(experimental)* | **Merge Queue**: serialized worktree integration gated by `validate` and `write-gate --ci` | Git |
| `engram bench` *(experimental)* | Compare engram against `grep` and Decomposition-RAG over `golden_tasks.yaml` | None |

## Projections & Integrations

| Command | Purpose | External Deps |
| :--- | :--- | :--- |
| `engram reindex` | Cross-platform refresh of the disposable `qmd` and Neo4j **Projections** | `qmd` / Neo4j |
| `engram sync-graph` | Idempotent, LLM-free Markdown-to-Neo4j Projection sync | Neo4j |
| `engram query` | Bounded Neo4j traversal (`expand`, `path`, `as-of`, `analytics`) through **Egress**; requires `--tenant` and `--roles` | Neo4j |
| `engram hook` | Unified `pre-write`, `post-write`, and `compact` handler for agent runtimes | None |
| `engram integrate` | Opt-in, non-destructive installer for OpenCode, Claude Code, and Antigravity ([details](integrations.md)) | None |
| `engram mcp` *(experimental)* | Optional read-only stdio MCP server for the same four graph reads; requires `--tenant` and `--roles` at startup | Neo4j |

## Graph reads and access

`engram query`, `engram mcp`, and `engram egress graph` all read through **Egress**. Neo4j finds the candidates, and the Markdown in `--root` (default: the current directory) decides what the caller sees:

- Every **Node** in a result is checked against its current `tenant` and `acl`, including the Nodes inside each `chain`. A Projection that is out of date cannot widen access.
- `path` answers `found: false` when there is no route, when a Node does not exist, and when a Node on the route is denied. It does not say which.
- `analytics` computes hubs, clusters, and every count from authorized Nodes only.
- Only the `engram-admin` role sees **Source** and Resource nodes.

```bash
engram query expand /wiki/entities/aurora-gateway.md --root <vault> --tenant default --roles engram-reader
```

Give an MCP client the **Tenant** and roles when it starts the server. The tools do not accept them as arguments, so the model cannot choose its own access:

```json
{
  "mcpServers": {
    "engram-graph": {
      "command": "engram",
      "args": ["mcp", "--root", "<vault>", "--tenant", "default", "--roles", "engram-reader"]
    }
  }
}
```

Like other Egress reads, each graph read adds a line to `metrics.jsonl` in the Vault.

## Reading `bench` output

`engram bench` prints one row per stack. `acc` and `cite` are averages over the benchmark tasks:

- `acc` measures fact recall in the retrieved text: the share of a task's `expected_facts` strings that appear in it. No model answer is scored.
- `cite` is the share of a task's checked Claims whose recorded hash equals the SHA-256 of the Source Span, taken from the `.claims/` sidecars of the returned Nodes. The `grep` and Decomposition-RAG baselines do not check Claims, so their `cite` is always 0.000.
