# engram — Agent Rules

**Purpose.** Store decision provenance, cross-source synthesis, and ruled-out
approaches. Never mirror fast-changing source code: the repository stays the
source of truth, and a second copy here would rot.
<!-- why: engram is memory, not a shadow checkout of the codebase. -->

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

## Consolidation

Revise canonical claims only against evidence in `_sources/` or a failing hash
reported by the validator. If a hash fails, treat the source as suspect, log
the failure, and do not edit claims until provenance is restored.
<!-- why: this is the guardrail against drift and memory poisoning. -->
Run `python engram/scripts/validate.py` before committing. It gates
frontmatter, typed-edge and link resolution, source hashes, and staleness.
<!-- why: automated gates catch link rot, stale pages, and hash drift deterministically. -->

## Rule hygiene

Every rule above carries an inline why comment. When a rule stops earning its
cost, cite the reason it was added, then delete or replace it in the same
change.
<!-- why: unexplained rules become cargo cult and can never be pruned safely. -->
