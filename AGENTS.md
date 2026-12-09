# engram — Agent Rules

**Purpose.** Store decision provenance, cross-source synthesis, and ruled-out
approaches. Never mirror fast-changing source code: the repository stays the
source of truth, and a second copy here would rot.
<!-- why: engram is memory, not a shadow checkout of the codebase. -->

**Source of truth.** Git-tracked Markdown is canonical. The `qmd` index,
embeddings, SQLite files, and caches are disposable and never authoritative.
<!-- why: a derived index can be rebuilt; provenance lives in the Markdown and hashes. -->

## Ingest: Preserve -> Digest -> Log

1. **Preserve.** Copy raw input verbatim into `_sources/` as
   `YYYY-MM-DD-<slug>.md`, record its SHA-256, and never edit or overwrite it.
   <!-- why: a hash-checked original lets later agents prove what was actually said. -->
2. **Digest.** Draft in `research/` with `status: draft`; promote to
   `wiki/concepts/`, `wiki/entities/`, or `wiki/decisions/` only when claims
   are source-grounded and stable.
   <!-- why: staging keeps half-formed synthesis out of the canonical graph. -->
3. **Cite.** Add `sources: [{id, resource, sha256}]` to frontmatter, cite
   claims inline as `[^id]`, and link with bundle-relative paths such as
   `/wiki/decisions/0001-tier-1-markdown-graph.md`.
   <!-- why: claim-level provenance and portable links are what make the bundle auditable and movable. -->
4. **Flag conflicts.** Never silently overwrite a contradicting claim. Add a
   `> CONFLICT:` callout naming both sources and leave the resolution explicit.
   <!-- why: a silent overwrite destroys evidence that a disagreement existed. -->
5. **Log.** Append every ingest, promotion, and audit to `log.md`; never edit
   or reorder past entries.
   <!-- why: the log preserves chronology that file history alone cannot show. -->

## Retrieve: four routes
1. **Exact terms / existence checks.** Use native `grep`/`glob` or `qmd search`
   (BM25, no model load) when the term, filename, or phrase is known.
   <!-- why: exact lookup is faster and more reliable than loading embedding models. -->
2. **Conceptual / paraphrased recall.** Use structured `qmd query` with
   `intent:`, `lex:`, and `vec:` lines; inspect snippets and open only the top
   2–5 pages. Use `--no-rerank` when local expansion/rerank models are absent.
   <!-- why: hybrid recall finds different wording, but claims need full-page context. -->
3. **Mandatory exact fallback.** If `qmd query` returns weak or surprising
   results, re-run `qmd search` or `grep` before concluding a topic is missing.
   <!-- why: rerankers can demote an exact match below a plausible near-miss. -->
4. **Relationship traversal.** Follow `depends_on`, `supersedes`, `contradicts`,
   `related`, and bundle-relative links directly; keep traversal bounded.
   <!-- why: typed edges and links are the graph; broad crawling is token-expensive. -->
## Consolidation

Revise canonical claims only against evidence in `_sources/` or a failing hash
reported by the validator. If a hash fails, treat the source as suspect, log
the failure, and do not edit claims until provenance is restored.
<!-- why: this is the guardrail against drift and memory poisoning. -->
Run offline lint or consolidation edits on an isolated Git branch or worktree
for human review; never silently cascade edits across canonical pages.
<!-- why: broad automated rewrites hide errors and make provenance hard to audit. -->
Run `python engram/scripts/validate.py` before committing. It gates
frontmatter, typed-edge and link resolution, source hashes, staleness, orphans,
duplicate candidates, and open conflicts.
<!-- why: automated gates catch link rot, stale pages, and hash drift deterministically. -->
## Tier 2 maintenance

- Run `qmd mcp --http --host 127.0.0.1 --daemon`; endpoint
  `http://127.0.0.1:8181/mcp` and `.mcp.json` match. On Windows, drop
  `--daemon` if the child identity check fails.
  <!-- why: a long-lived local server keeps models warm and avoids per-query cold starts. -->
- Once per clone, set `core.hooksPath` to `scripts/git-hooks` and `chmod +x`
  `scripts/reindex.sh scripts/git-hooks/post-commit`; `QMD_SKIP_REINDEX=1` skips.
  <!-- why: a versioned hooks path survives fresh clones and keeps the index current. -->
- Keep one short MOC per domain under `wiki/mocs/`, linking that domain's hub
  nodes; do not add a global `index.md`.
  <!-- why: focused entry points stay accurate; a global index duplicates and rots. -->
- Never commit `*.sqlite`, `*.sqlite-*`, `.qmd/`, model caches, or other derived
  index state.
  <!-- why: derived state is disposable and would bloat diffs and clones. -->
## Rule hygiene

Every rule above carries an inline why comment. When a rule stops earning its
cost, cite the reason it was added, then delete or replace it in the same
change.
<!-- why: unexplained rules become cargo cult and can never be pruned safely. -->
