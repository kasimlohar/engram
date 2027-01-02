# engram architecture

How a **Vault** is laid out, how content moves through the three **Gates**, and what a **Node** looks like on disk. Terms in **bold** are defined in [GLOSSARY.md](../GLOSSARY.md). For the reasons behind these choices, see [Why engram](why-engram.md).

## The problem

Plain Markdown wikis break down in production along predictable failure modes: claims silently go stale beneath source changes, unconstrained traversal multiplies query tokens, concurrent writes collide, agent instructions bloat, and memory can be poisoned through queries alone (MINJA-style injections).

engram addresses those gaps in code rather than relying on prompt rules alone.

## Data flow

```text
External Inputs
  │
  ▼
engram ingress          allowlist, PII/secret redaction, obfuscation strip
  │
  ▼
_sources/               immutable SHA-256 Sources + .ingress/ receipts
  │
  ▼
engram write-gate       5-stage check: flags, SHA-256/.claims/, trust_tier,
  │                     fail-closed 4-eyes review, Conflict escalation
  ├──(reject)──▶ _quarantine/
  │
  ▼ (pass)
wiki/ + .claims/        Canonical Nodes (OKF v0.2 Markdown) + Span hashes
  │
  ├──▶ qmd              disposable hybrid search Projection
  ├──▶ Neo4j            disposable bi-temporal graph Projection
  ├──▶ dream / merge-queue   isolated Git worktree Consolidation
  │
  ▼
engram egress           code-enforced Tenant/ACL checks, read-time nonces,
                        --high-stakes Consensus Check, OKF v0.2 receipts
```

Git-tracked Markdown is always the source of truth. Search indexes and graph databases are **Projections**: disposable, rebuildable, and never authoritative.

## Vault anatomy

A Node's directory, not its `status` field, decides whether it is canonical ([ADR 0001](adr/0001-location-defines-canonical-status.md)).

| Directory / File | Mutability | Role |
| :--- | :--- | :--- |
| `_sources/` | Immutable | **Sources** pinned by SHA-256, plus `.ingress/` receipts |
| `research/` | Provisional | The **Staging Area**: Research Notes and Staged Nodes (`status: draft`) awaiting **Promotion** |
| `wiki/` | Write-gated | **Canonical Nodes**: `concepts/`, `entities/`, `decisions/`, and domain `mocs/` |
| `.claims/` | Deterministic | `#Lstart-Lend` SHA-256 **Span** sidecars that catch **Stale Claims** |
| `_archive/` | Immutable | **Archived Nodes**, linked through `valid_from` / `valid_to` |
| `_quarantine/` | Append/review | Rejected Write Gate payloads and **Lessons** (`lessons.md`) |
| `_errors/` | Managed loop | The **Error Book** (`error_book.yaml`) |
| `_attestations/` | Append-only | **Attestations**: OKF v0.2 `Attested Computation` receipts |
| `schema/` | Human-owned | LinkML ontology (`engram.yaml`), compiled JSON Schema/SHACL, URI allowlist |

Because every Node is plain Markdown with vault-relative links, any Vault also opens in Obsidian:

<p align="center">
  <img src="../assets/obsidian-graph.png" alt="Obsidian graph view of the demo vault, colored by directory." width="840" /><br />
  <sub><em>The demo vault in Obsidian's graph view: <code>wiki/</code> in teal, <code>_sources/</code> in amber, <code>research/</code> in purple, and isolated <code>_quarantine/</code> nodes in red.</em></sub>
</p>

## What a Node looks like

Excerpt from [`examples/demo-vault/wiki/concepts/cache-invalidation-strategy.md`](../examples/demo-vault/wiki/concepts/cache-invalidation-strategy.md):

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

Each **Claim** is anchored by a SHA-256 **Span** hash in [`.claims/concepts/cache-invalidation-strategy.json`](../examples/demo-vault/.claims/concepts/cache-invalidation-strategy.json):

```json
{
  "id": "claim-rfc014-ttl",
  "span": "/_sources/2026-01-10-aurora-architecture-rfc.md#L19-L20",
  "span_sha256": "17691c295eed4b87216a4774b5c966693796e10a5e4d01ae3badf098ec58997d",
  "status": "valid"
}
```

## External Projections

Core workflows run locally with no external services. When a corpus grows beyond direct file scanning (roughly 300–500+ Nodes) or needs multi-hop or point-in-time graph queries, add the optional Projections:

- **Hybrid search (`qmd`, Node.js >= 22):**

  ```bash
  npm install -g @tobilu/qmd
  engram reindex --root examples/demo-vault --skip-neo4j
  ```

- **Bi-temporal graph queries (Neo4j 5 via Docker):**

  ```bash
  docker compose up -d
  engram sync-graph --root examples/demo-vault
  engram query analytics --root examples/demo-vault --tenant default --roles engram-reader
  ```

  Neo4j only finds candidates. Every graph read goes through **Egress**, which checks each Node in the result against the `tenant` and `acl` in its Markdown, so a Projection that is out of date cannot show a Node to the wrong **Tenant**. See [graph reads and access](cli.md#graph-reads-and-access).

See [SETUP.md](../SETUP.md#4-optional-services-setup) for keeping `qmd` warm with `qmd mcp --http --daemon` and for Neo4j `.env` configuration. If `qmd` or Neo4j is unavailable, engram prints a setup hint and leaves the canonical Markdown untouched.
