# engram

**Git-backed, OKF v0.2-compatible Markdown knowledge graph engine for AI agents.**

Start with a zero-dependency plain-Markdown vault (`Tier 1`) in under 60 seconds, then graduate cleanly through hybrid search (`Tier 2`), Neo4j bi-temporal graphs and `.claims/` verification (`Tier 3`), governed RBAC/security gates (`Tier 4`), and experimental autonomous consolidation (`Tier 5`). Git-tracked Markdown remains the single source of truth at every tier.

## When to Use `engram` (and When NOT to)

Empirical benchmarks show sharp operational boundaries for agent memory:

- **Use `engram` for durable, cross-source reasoning:** Multi-hop dependency tracing, architecture decision provenance (`ADR`s), conflicting claims requiring audit trails, and research synthesis over weeks or months. Controlled evaluations lift cross-document multi-hop accuracy substantially when typed edges and claim grounding replace flat chunking.
- **Do NOT use `engram` for single-fact lookups over code or logs:** Plain `grep` / `ripgrep` matches compiled wikis on single-passage fact retrieval (`~0.84` vs `~0.83`) with zero compilation overhead. Never mirror fast-changing source code, high-frequency transactional event logs, or ephemeral chat transcripts into a wiki.
- **Keep traversal bounded:** Unconstrained multi-turn wiki exploration can multiply query tokens up to **21.2×** over single-round retrieval. Always route exact lookups through `grep` / BM25 first and cap multi-hop graph queries (`--hops <= 3`).

## 60-Second Tier 1 Quickstart

Zero third-party Python dependencies required for Tier 1 (`Python >= 3.11`):

```bash
pip install --no-deps .
engram init /tmp/test-vault --tier 1
engram validate /tmp/test-vault
```

Expected output:

```text
Initialized engram Tier 1 vault at /tmp/test-vault
Next: engram validate /tmp/test-vault
engram validation (tier 1): 1 node(s), 3 link document(s), 3 bundle link(s), 0 typed edge(s), 1 source reference(s)
engram hygiene: 0 orphan(s), 0 duplicate group(s), 0 open conflict(s)
engram agents: 8/60 instructions (8 rule block(s))
PASS: 0 errors, 0 warning(s)
```

Log a change and upgrade non-destructively when you outgrow plain Markdown:

```bash
engram log --root /tmp/test-vault --action ingest "Added initial architecture note"
engram upgrade /tmp/test-vault --to 2
```

## Tier 1–5 Progressive Graduation

| Tier | Extra (`pip install`) | What It Adds | Key Commands |
| :--- | :--- | :--- | :--- |
| **1 — Plain Markdown** | `engram` (0 deps) | OKF v0.2 frontmatter, bundle links, `_sources/` SHA-256 drift, `stale_after`, `AGENTS.md` budget | `engram init`, `engram validate`, `engram lint`, `engram log` |
| **2 — Hybrid Search** | `engram[tier2]` | Domain MOCs (`wiki/mocs/`), zero-dep BM25 fallback, `qmd` collection & `post-commit` hook, orphan/duplicate/conflict hygiene | `engram search`, `engram index --install-hook`, `engram upgrade --to 2` |
| **3 — Graph & Claims** | `engram[tier3]` | Disposable Neo4j projection, bi-temporal `as-of` traversal, `.claims/` line-span SHA-256 verification, 3-band entity resolution, worktree consolidation | `engram sync-graph`, `engram query {expand,path,as-of,analytics}`, `engram resolve`, `engram mcp` |
| **4 — Governed Enterprise** | `engram[tier4]` | LinkML -> JSON Schema / SHACL validation, deterministic `ingress` sanitization & PII redaction, fail-closed 5-stage `write-gate`, code-enforced tenant/ACL `egress`, OKF v0.2 export | `engram compile-schema`, `engram ingress`, `engram write-gate`, `engram egress`, `engram export-catalog` |
| **5 — Autonomous Defense** *(experimental)* | `engram[tier5]` | Worktree-isolated `dream` pass with Mapmaker size budgets, 5-stage self-correcting `error-book`, `--high-stakes` A-MemGuard consensus, runtime `attest` receipts, `merge-queue`, no-wiki `bench` | `engram dream`, `engram error-book`, `engram attest`, `engram merge-queue`, `engram bench` |

## Try the Synthetic Demo Vault (`examples/demo-vault/`)

`examples/demo-vault/` is a self-contained 12-node knowledge graph (fictional *Northstar Payments Platform*) containing **1 intentional unresolved conflict** and **1 intentional stale `.claims/` entry** so you can observe deterministic detection right out of the box:

```bash
engram validate examples/demo-vault
```

Reproduce the no-wiki `grep` control benchmark over `examples/demo-vault/`:

```bash
engram bench examples/demo-vault --baseline grep --no-metrics
```

```text
engram benchmark (8 tasks, staleness=0.3333, compile+dream=1000 tok, break_even=None queries):
  engram_stack           acc=1.000 cite=0.167 lat=47.12ms tok=3469 ({'single_fact': 1.0, 'multi_hop': 1.0, 'contradiction_temporal': 1.0})
  baseline_grep          acc=0.750 cite=0.000 lat=0.05ms tok=2114 ({'single_fact': 1.0, 'multi_hop': 0.5, 'contradiction_temporal': 0.75})
```

Both stacks match (`1.000`) on `single_fact` lookups, while typed frontmatter traversal and provenance citations lift `multi_hop` accuracy from `0.500` (`grep`) to `1.000` (`engram_stack`) with verifiable claim citations.

## Agent Integrations (`integrations/`)

Drop a minimal `<20`-line starter config into your agent runtime:

- **Claude Code:** [integrations/claude-code/CLAUDE.md](integrations/claude-code/CLAUDE.md) & [settings.json](integrations/claude-code/settings.json)
- **OpenCode:** [integrations/opencode/AGENTS.md](integrations/opencode/AGENTS.md) & [opencode.json](integrations/opencode/opencode.json)
- **Cursor:** [integrations/cursor/.cursor/rules/engram.mdc](integrations/cursor/.cursor/rules/engram.mdc)
- **GitHub Actions:** [integrations/github-actions/validate.yml](integrations/github-actions/validate.yml) & [dream.yml](integrations/github-actions/dream.yml)

## Security & Governance

See [SECURITY.md](SECURITY.md) for our threat model covering indirect prompt injection, MINJA memory poisoning, trust monotonicity, quarantine handling, and private disclosure, and [CONTRIBUTING.md](CONTRIBUTING.md) for local development setup.

## License

Apache License 2.0 — see [LICENSE](LICENSE).
