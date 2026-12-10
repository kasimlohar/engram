# engram

**Git-backed, OKF v0.2-compatible Markdown knowledge graph for AI agents.**

`engram` compiles raw evidence into versioned, human-auditable Markdown nodes with
SHA-256 source provenance, deterministic source-span claims (`.claims/`), LinkML
ontology validation, Ingress/Write/Egress security gates, offline dreaming,
closed-loop Error Book learning, and optional disposable `qmd` / Neo4j projections.

Git-tracked Markdown is always the single source of truth; derived vector and
graph databases are disposable and never authoritative.

---

## Architecture Overview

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

---

## Installation

Requires Python 3.11+. All core validation, security gates, dreaming, Error Book,
attestation, catalog export, and local benchmark commands ship in a single
package with zero required third-party Python dependencies.

```bash
pip install -e .
```

Or with `uv`:

```bash
uv sync
```

---

## Quickstart (Demo Vault)

The repository includes a synthetic 13-node knowledge graph in
[`examples/demo-vault/`](examples/demo-vault/) showcasing domain MOCs, bi-temporal
decisions, an intentional `> CONFLICT:` callout, `.claims/` source-span hashes, a
quarantined write sample, an Error Book entry, and an `Attested Computation` receipt.

Run these commands from the repository root:

```bash
engram validate --root examples/demo-vault
engram attest --root examples/demo-vault verify
engram error-book --root examples/demo-vault status
engram export-catalog --root examples/demo-vault --dry-run
engram egress --root examples/demo-vault read /wiki/entities/aurora-gateway.md --tenant default --roles engram-reader
engram egress --root examples/demo-vault search "Sliding Window" --tenant default --roles engram-reader
engram bench --root examples/demo-vault --baseline grep --dry-run
```

Initialize a fresh standalone vault in any directory:

```bash
engram init /tmp/my-vault
engram validate --root /tmp/my-vault
```

---

## External Prerequisites (Optional Projections)

Core workflows (`init`, `validate`, `ingress`, `write-gate`, `egress read`,
`dream`, `error-book`, `attest`, `merge-queue`, `export-catalog`, `bench`) run
with no external services. Derived projections use:

- **Hybrid Search (`qmd`, Node.js >= 22):**

  ```bash
  npm install -g @tobilu/qmd
  ```

- **Bi-Temporal Graph Queries (Neo4j 5 via Docker):**

  ```bash
  docker compose up -d
  engram sync-graph --root examples/demo-vault
  engram query --root examples/demo-vault analytics
  ```

If `qmd` or Neo4j is unavailable, `engram` prints a setup hint and never corrupts
canonical Markdown state.

---

## When to Use / When NOT to Use

**Use `engram` when:**

- Agents answer recurring multi-hop or cross-document synthesis questions over weeks or months.
- You need auditable claim provenance (`.claims/` span hashes), explicit `> CONFLICT:` tracking, and bi-temporal decision history.
- Untrusted external inputs or multi-tenant ACL boundaries require deterministic code gates (`ingress`, `write-gate`, `egress`) rather than prompt-only rules.

**Do NOT use `engram` when:**

- Native `grep` or codebase search already solves single-fact lookups directly against source code.
- Data is ephemeral conversational state, high-frequency append-only telemetry/logs, or a fast-changing source repository where a second Markdown copy would rot.
- You need sub-millisecond row-level OLTP transactions (use a relational database).

---

## Agent Integration

Wire `engram` into **OpenCode**, **Claude Code**, or **Google Antigravity** with
the opt-in, non-destructive installer (preview changes first with `--dry-run`):

```bash
engram integrate opencode --dry-run
engram integrate claude --scope project
engram integrate antigravity --scope project
engram integrate all --scope project --with-git-hook
```

What each integration installs (keeping 90% of logic in the `engram` Python CLI):

- **Shared Core (`integrations/common/`):** A `<=15`-line `AGENTS.snippet.md` root pointer, canonical skills (`engram`, `engram-ingest`, `engram-validate`, `engram-dream`), and a detached `post-commit` Git hook.
- **OpenCode (`integrations/opencode/`):** Nested `/engram/ingest`, `/engram/validate`, and `/engram/dream` (`subagent: true`) commands, a thin `plugins/engram.js` shim calling `engram hook opencode`, and automatic `.claude/skills/` reuse to prevent duplicate-skill collisions.
- **Claude Code (`integrations/claude-code/`):** `settings.json` hooks (`PreToolUse`, `PostToolUse`, `SessionStart` `compact`) wired to `engram hook claude` with graceful degradation when `engram` is absent, plus `disable-model-invocation: true` on `engram-ingest` and `engram-dream`.
- **Google Antigravity (`integrations/antigravity/`):** Glob-scoped `.agents/rules/engram.md` (`trigger: glob`, `globs: "engram/**/*.md"`) and `.agents/hooks.json` matching `write_file|edit_file` via `engram hook antigravity`.
- **CI Workflow:** [`integrations/github-actions/engram-ci.yml`](integrations/github-actions/engram-ci.yml).

Single-file fast validation for edited nodes:

```bash
engram validate --file examples/demo-vault/wiki/entities/aurora-gateway.md
```

---

## License

Apache License 2.0 — see [`LICENSE`](LICENSE).
