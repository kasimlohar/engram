---
type: Decision
title: "Gate canonical writes with a deterministic validator"
status: stable
generated:
  by: claude-code
  at: 2026-12-09T10:59:32Z
verified:
  - by: human:kasimlohar
    at: 2026-12-09T16:35:00Z
trust_tier: trusted
tenant: default
acl:
  - engram-reader
  - engram-editor
  - engram-admin
stale_after: 2027-06-09
sources:
  - id: research
    resource: /_sources/2026-12-09-agent-markdown-kg-research.md
    sha256: 0bb52441c57d08a711da3bc217f910e84461efbb9c3cc7710c5a6fb09329357a
  - id: brief
    resource: /_sources/2026-12-09-tier-2-hybrid-retrieval.md
    sha256: 00f4569cafaa6b7e59f4953717d6e040d5a1e72d9ee6f17ac4514388bc520ca6
depends_on:
  - /wiki/concepts/source-hash-provenance.md
related:
  - /wiki/decisions/0001-tier-1-markdown-graph.md
  - /wiki/decisions/0003-tier-2-hybrid-retrieval.md
  - /wiki/concepts/compilation-first-memory.md
---

# Gate canonical writes with a deterministic validator

## Context

Agent-maintained graphs fail in predictable ways: broken links after renames,
frontmatter drift, source hashes that no longer match the bytes on disk, and
claims that outlive their freshness date. Agent prompts are not a reliable
gate; the same model that writes a page can rationalize skipping its own
checks.[^research]

The research record also warns against unconstrained compilation: unpruned
instructions and stale pages accumulate, and confidently wrong Markdown
suppresses the verification that would catch it.[^research]

## Decision

Every write to `research/` or `wiki/` must pass:

```bash
python engram/scripts/validate.py
```

before commit. The validator is deterministic, zero-dependency, and exits
non-zero on:

1. missing or invalid required frontmatter,
2. bundle-relative Markdown links that do not resolve inside `engram/`,
3. typed-edge targets (`depends_on`, `supersedes`, `contradicts`, `related`)
   that do not resolve inside `engram/`,
4. `sources[].sha256` values that do not match the current `_sources/` bytes,
5. pages whose `stale_after` has passed,
6. wiki pages with no incoming bundle link or typed edge (orphans),
7. candidate duplicate pages whose normalized filename, title, or aliases
   collide,
8. open `> CONFLICT:` callouts without a `Resolution:` line.

Items 1–5 fail the run; items 6–8 are reported as warnings so a human can
review hygiene findings before consolidating.[^brief]

## Consequences

- **Positive:** schema, link, edge, hash, and freshness failures are caught
  before they reach canonical history.
- **Positive:** the gate runs locally and in CI without a model call.
- **Positive:** orphan, duplicate, and conflict findings surface graph decay
  that link checking alone cannot see.[^brief]
- **Negative:** the validator checks that edge targets exist, but not
  higher-order graph semantics such as cycles, symmetry, or contradiction
  resolution.
- **Negative:** duplicate detection is heuristic; a collision is a candidate
  for review, not proof that two pages are redundant.[^brief]
- **Guardrail:** a failing hash means stop and restore provenance, not rewrite
  the claim to match the new bytes.[^research]
- **Process:** offline lint and consolidation edits run on an isolated branch
  or worktree for human review, never as silent cascades across canonical
  pages.[^brief]

## Ruled out

- **Relying on agent self-review.** A model can write a page and approve it in
  the same pass; deterministic code is the independent check.[^research]
- **Using a vector index as the validation layer.** Similarity search does not
  prove schema conformance, link resolution, or byte-level provenance.[^research]

[^research]: [Agent-maintained Markdown knowledge graphs — research snapshot](/_sources/2026-12-09-agent-markdown-kg-research.md)
[^brief]: [Tier 2 hybrid retrieval upgrade brief](/_sources/2026-12-09-tier-2-hybrid-retrieval.md)
