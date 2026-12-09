# OpenCode Agent Pointer

Knowledge compilation rules live in `./AGENTS.md` (kept within strict token budgets).

- Store raw evidence in `_sources/`, drafts in `research/`, and verified pages in `wiki/`.
- Search first with `engram search` or `grep`; reserve multi-hop graph queries for `engram query`.
- Validate before every commit: `engram validate`.
- Append ingestion and audit events: `engram log --action ingest "<summary>"`.
