# engram — Agent Rules

**Purpose.** Store decision provenance, cross-source synthesis, and ruled-out
approaches. Never mirror fast-changing source code: the repository stays the
source of truth, and a second copy here would rot.
<!-- why: engram is memory, not a shadow checkout of the codebase. -->

**Source of truth.** Git-tracked Markdown is canonical. The `qmd` index, Neo4j
graph, embeddings, SQLite files, and caches are disposable and never authoritative.
<!-- why: derived indexes can be rebuilt; provenance lives in Markdown and hashes. -->

## Ingest: Preserve -> Digest -> Log

1. **Preserve.** Route external inputs through `engram ingress` into `_sources/` as
   `YYYY-MM-DD-<slug>.md`, record its SHA-256, and never edit or overwrite it.
   <!-- why: sanitized, hash-checked originals prove what was actually said. -->
2. **Digest.** Draft in `research/` with `status: draft`; promote to
   `wiki/concepts/`, `wiki/entities/`, or `wiki/decisions/` only when claims
   are source-grounded and stable.
   <!-- why: staging keeps half-formed synthesis out of the canonical graph. -->
3. **Cite.** Add `sources: [{id, resource, sha256}]` to frontmatter, cite
   claims inline as `[^id]`, and link with vault-relative paths such as
   `/wiki/decisions/0001-example.md`.
   <!-- why: claim-level provenance and portable links keep the vault auditable and movable. -->
4. **Flag conflicts.** Never silently overwrite a contradicting claim. Add a
   `> CONFLICT:` callout naming both sources and leave the resolution explicit.
   <!-- why: a silent overwrite destroys evidence that a disagreement existed. -->
5. **Log.** Append every ingest, promotion, and audit to `log.md`; never edit
   or reorder past entries.
   <!-- why: the log preserves chronology that file history alone cannot show. -->

## Retrieve: five routes

1. **Exact terms / existence checks.** Use native `grep`/`glob` or `qmd search`
   when the term, filename, or phrase is known.
   <!-- why: exact lookup is faster and more reliable than loading embedding models. -->
2. **Conceptual / paraphrased recall.** Use `engram egress search --mode hybrid`
   and open only the top 2–5 Nodes.
   <!-- why: hybrid recall finds paraphrased wording, while claims need full-Node context. -->
3. **Mandatory exact fallback.** If hybrid search returns weak or surprising
   results, re-run with BM25 or `grep` before concluding a topic is missing.
   <!-- why: rerankers can demote an exact match below a plausible near-miss. -->
4. **Relationship traversal.** Follow `depends_on`, `supersedes`, `contradicts`,
   `related`, and vault-relative links directly; keep traversal bounded.
   <!-- why: typed edges and links are the graph; broad crawling is token-expensive. -->
5. **Multi-hop & temporal queries.** Use `engram query` (`expand`, `path`,
   `as-of`, `analytics`) or `engram egress graph` for dependency chains and
   point-in-time history. Pass the `--tenant` and `--roles` you were given.
   <!-- why: bounded Neo4j traversal beats multi-turn file crawling on multi-hop queries; both flags are required, and agents must not choose their own access. -->

## Consolidation, security & governance

- **Validate.** Run `engram validate` before committing; it gates frontmatter,
  LinkML schema, links, source and `.claims/` span hashes, orphans, and conflicts.
  <!-- why: deterministic gates catch link rot, stale spans, and hash drift before merge. -->
- **Claims discipline.** Never mark a canonical node `verified` while any entry
  in its `.claims/` sidecar has a mismatched or stale source-span hash.
  <!-- why: document-level verification must not mask drifted source spans. -->
- **Ingress -> Write Gate -> Egress.** Route external inputs through
  `engram ingress`, canonical `wiki/` promotions through `engram write-gate`,
  and agent reads/searches through `engram egress`.
  <!-- why: prompt rules cannot enforce confidentiality or block smuggling; code gates must. -->
- **Human PR escalation.** Escalate `_quarantine/` rejections, `trust_tier`
  downgrade attempts, and claim contradictions to human PR review.
  <!-- why: unverified or conflicting inputs must never silently overwrite canonical knowledge. -->
- **Isolated consolidation.** Run `engram dream`, `engram consolidate`, and
  `engram merge-queue` in isolated Git worktrees with single-writer partitioning;
  log recurring failures via `engram error-book` and attest sensitive runs via
  `engram attest`.
  <!-- why: isolated worktrees and closed-loop constraints prevent merge races and prompt bloat; retire_when: single-writer offline use only. -->

## Rule hygiene

Keep this file under 150 instructions; every rule carries an inline why comment
and optional retirement condition.
<!-- why: a conservative instruction budget limits prompt growth and instruction-following decay; see docs/why-engram.md. -->
