# engram AGENTS.md (Tier 1 — Plain Markdown)

- Store decision provenance, cross-source synthesis, and ruled-out approaches here rather than mirroring source code files <!-- why: compiled graphs match grep on single facts and add value only on multi-source synthesis -->
- Preserve raw evidence verbatim in `_sources/` with its SHA-256 hash and never edit saved `_sources/` files <!-- why: hash drift breaks claim traceability and silent mutations rewrite provenance -->
- Draft updates in `research/` (`status: draft`) before promoting atomic pages to `wiki/{concepts,entities,decisions}/` <!-- why: staging prevents unverified extractions from corrupting canonical nodes -->
- Use bundle-relative links (`/wiki/...`) and OKF v0.2 frontmatter with `[^id]` footnote citations matching `sources[].id` <!-- why: tool-agnostic standard links survive migrations and support deterministic checks -->
- Flag contradictions with explicit `> CONFLICT:` callouts rather than silently overwriting prior claims <!-- why: contradictory evidence requires human adjudication instead of quiet data loss -->
- Revise canonical claims only against recorded `_sources/` evidence or failing hashes, never speculation <!-- why: plausible guesswork degrades factual reliability -->
- Run `engram validate` before every commit and append an entry to `log.md` on each ingest, promotion, or audit <!-- why: deterministic validation and chronological logs keep bundle integrity inspectable -->
- Keep this file concise with an inline `why` comment on every rule <!-- why: bloated instructions consume context budget and stall rule retirement -->
