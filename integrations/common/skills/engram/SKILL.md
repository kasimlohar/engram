---
name: engram
description: >-
  Query, navigate, and maintain the Git-backed OKF v0.2 Markdown knowledge graph in
  `engram/`. Activate before architectural decisions, multi-source synthesis, checking
  why a past trade-off was made, or editing files under `engram/wiki/` or `engram/research/`.
---

# engram Knowledge Graph Workflow

Follow `engram/AGENTS.md` (single source of truth in Git-tracked Markdown; `qmd` and Neo4j are disposable).

## 5-Route Retrieval

1. **Exact terms / existence checks:** Use `grep`/`glob` or `qmd search` (fast BM25, no model load).
2. **Conceptual / paraphrased recall:** Use `qmd query` (`intent:`, `lex:`, `vec:`); inspect snippets and open only the top 2–5 pages.
3. **Mandatory exact fallback:** If `qmd query` returns weak results, re-run `qmd search` or `grep` before concluding a topic is missing.
4. **Relationship traversal:** Follow typed frontmatter edges (`depends_on`, `supersedes`, `contradicts`, `related`) and vault-relative `/wiki/...` links.
5. **Multi-hop, temporal & RBAC egress:** Use `engram query expand|path|as-of|analytics --root engram --tenant <t> --roles <r>` for bounded Neo4j traversal and `engram egress --root engram read|search|graph --tenant <t> --roles <r>` for nonce-wrapped reads (`--high-stakes` enables A-MemGuard consensus). Both check every Node's Tenant and ACL in code. Pass the Tenant and roles you were given; never choose your own.

## OKF v0.2 & `.claims/` Discipline

- Require YAML frontmatter: `type`, `title`, `status`, `generated`, `stale_after`, `sources`, `trust_tier`, `tenant`, `acl`.
- Cite every material claim inline with `[^id]` footnotes matching `sources[].sha256` in `engram/_sources/`.
- Never mark a node `verified` while any entry in its `engram/.claims/` sidecar has a mismatched `span_sha256`.
- Flag disagreements explicitly with `> CONFLICT:` callouts rather than silently overwriting claims.
- Never edit `engram/_sources/` or `engram/_archive/` directly; validate edits with `engram validate --file <path>`.
