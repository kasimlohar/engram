# Claude Code — engram Memory Pointer

This repository uses an `engram` OKF v0.2 knowledge graph for durable decisions and provenance.
Read `@AGENTS.md` inside your vault before editing `wiki/`, `_sources/`, or `research/`.

- Retrieve knowledge only via `engram egress search "<query>" --tenant default --roles engram-reader` or `engram egress read <path>`.
- Traverse dependencies or point-in-time history via `engram query expand <path>` or `engram query as-of <path> --date <ISO-8601>`.
- Sanitize new external inputs via `engram ingress --source-uri <uri> --slug <slug> --input <file>` before drafting.
- Validate all edits before committing: `engram validate`.
