---
type: Decision
title: "Gate canonical writes with a deterministic validator"
status: stable
generated:
  by: claude-code
  at: 2026-12-09T10:59:32Z
stale_after: 2027-06-09
sources:
  - id: research
    resource: /_sources/2026-12-09-agent-markdown-kg-research.md
    sha256: 0bb52441c57d08a711da3bc217f910e84461efbb9c3cc7710c5a6fb09329357a
depends_on:
  - /wiki/concepts/source-hash-provenance.md
related:
  - /wiki/decisions/0001-tier-1-markdown-graph.md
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
5. pages whose `stale_after` has passed.

## Consequences

- **Positive:** schema, link, edge, hash, and freshness failures are caught
  before they reach canonical history.
- **Positive:** the gate runs locally and in CI without a model call.
- **Negative:** the validator checks that edge targets exist, but not
  higher-order graph semantics such as cycles, symmetry, or contradiction
  resolution.
- **Guardrail:** a failing hash means stop and restore provenance, not rewrite
  the claim to match the new bytes.[^research]

## Ruled out

- **Relying on agent self-review.** A model can write a page and approve it in
  the same pass; deterministic code is the independent check.[^research]
- **Using a vector index as the validation layer.** Similarity search does not
  prove schema conformance, link resolution, or byte-level provenance.[^research]

[^research]: [Agent-maintained Markdown knowledge graphs — research snapshot](/_sources/2026-12-09-agent-markdown-kg-research.md)
