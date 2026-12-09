Upgrade the existing Markdown knowledge graph in `engram/` from Tier 1 to Tier 2. Add a disposable local hybrid search index (`qmd`), domain Maps of Content, automated post-commit reindexing, and graph-hygiene checks. Keep Git-tracked Markdown as the sole source of truth—never commit SQLite databases or local caches.

### 1. Set Up Local Hybrid Search (`qmd`)
- Verify Node.js >= 22 (or Bun) and install `qmd` (`npm install -g @tobilu/qmd`).
- Index `engram/` and add path-scoped context descriptions so retrieval distinguishes canonical nodes from drafts and raw evidence:
  - `qmd collection add ./engram --name engram`
  - `qmd context add qmd://engram/wiki "Canonical, verified knowledge nodes"`
  - `qmd context add qmd://engram/research "Provisional staging drafts"`
  - `qmd context add qmd://engram/_sources "Immutable raw source evidence"`
- Build local embeddings with `qmd embed -c engram`.
- Add `*.sqlite`, `*.sqlite-*`, and any local cache directories to `.gitignore`.

### 2. Automate Reindexing & Configure MCP
- Create `engram/scripts/reindex.sh` running `qmd update && qmd embed -c engram`.
- Wire `engram/scripts/reindex.sh` into a Git `post-commit` hook that triggers only when files under `engram/` change.
- Add or document the local MCP config for `qmd mcp` (prefer `qmd mcp --http --daemon` to keep local models warm and avoid cold-start delays).

### 3. Add Domain Maps of Content (`engram/wiki/mocs/`)
- Create `engram/wiki/mocs/` for focused per-domain entry points instead of a single global `index.md`.
- Keep each MOC short: a one-line scope summary and bundle-relative links (`/wiki/...`) to that domain's core hub nodes.

### 4. Update `engram/AGENTS.md` with Hybrid Retrieval Rules
Keep `engram/AGENTS.md` under 80 lines (with an inline *why* comment on every rule) and add four retrieval routes:
1. **Exact terms / existence checks:** Use native `grep`/`glob` or `qmd search` (fast BM25, no model load).
2. **Conceptual / paraphrased recall:** Use `qmd query`, inspect snippets first, and open only the top 2–5 pages.
3. **Mandatory exact fallback:** If `qmd query` returns weak results, re-run with `qmd search` or `grep` before concluding a topic is missing (rerankers can demote exact matches).
4. **Relationship traversal:** Follow typed frontmatter edges (`depends_on`, `supersedes`, `contradicts`, `related`) and bundle-relative links directly.

### 5. Extend Deterministic Hygiene (`engram/scripts/validate.py`)
Expand `engram/scripts/validate.py` to also report:
1. Orphan pages in `engram/wiki/` with zero incoming links.
2. Candidate duplicate entities (normalized filename, title, or `aliases` collisions).
3. Open `> CONFLICT:` callouts awaiting resolution.
- Require offline lint or consolidation edits to run on an isolated Git branch or worktree for human review—never silently cascade edits across canonical pages.

### 6. Verify End-to-End
Run `engram/scripts/reindex.sh`, test one exact query (`qmd search`) and one paraphrased query (`qmd query`) against the existing sample notes, run `engram/scripts/validate.py`, and confirm `git status` shows no untracked index files.
