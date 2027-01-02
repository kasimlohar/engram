# engram Setup Guide

Complete installation, configuration, optional service setup, agent integration, and troubleshooting instructions for `engram`.

---

## 1. Prerequisites (Required vs. Optional)

| Component | Requirement | Needed For |
| :--- | :--- | :--- |
| **Python 3.11+ & Git** | **Required** | Core engine (`init`, `validate`, `ingress`, `write-gate`, `egress` file/RBAC filtering, `hook`, `integrate`, `dream`, `error-book`, `attest`, `export-catalog`, `bench`, `merge-queue`, `consolidate`) |
| **Node.js >= 22 (or Bun) + `@tobilu/qmd`** | Optional | Local hybrid search (`engram reindex`, `qmd` backend in `engram egress search`) |
| **Docker & Docker Compose** | Optional | Local Neo4j 5 Community graph projection (`engram sync-graph`, `engram query`, `engram egress graph`, `engram mcp`) |
| **Agent / Model Harness** | Optional | Extraction & 4-eyes review JSON verdicts passed to `engram write-gate` (`src/engram/` itself makes zero outbound LLM API calls and reads zero LLM API key env vars; optional `engram dream --open-pr` uses `gh` CLI / `GH_TOKEN`) |
| **`gitleaks`** | Optional | Scanning repository history for leaked secrets before opening a PR |

---

## 2. Install `engram` (Cross-Platform)

To use `engram` without changing it, skip the clone and install the published package from PyPI (the distribution is named `engram-kg`; the CLI is `engram`):

```bash
uv tool install engram-kg   # global CLI on PATH, or: pip install engram-kg
```

The rest of this section installs from source, for contributors. Clone the repository and enter the project directory first:

```bash
git clone https://github.com/kasimlohar/engram.git
cd engram
```

### Option A: Using `uv` (Recommended)

`uv` handles virtual environments, Python 3.11+ management, and global CLI installation cleanly across platforms.

**Project virtual environment (includes `pytest` dev dependency):**

```bash
uv sync
```

**Global `PATH` install (so `engram` works from any repo and inside agent hooks):**

- **macOS / Linux (`bash`/`zsh`):**

  ```bash
  uv tool install --editable .
  ```

- **Windows (PowerShell):**

  ```powershell
  uv tool install --editable .
  ```

  *(Ensure `%USERPROFILE%\.local\bin` is in your User `PATH`; `uv` adds this directory on install.)*

### Option B: Using `python -m venv` + `pip`

These steps install from a source checkout, for working on `engram` itself. To just use it, run `pip install engram-kg` inside the activated environment instead of `pip install -e .` (the distribution is named `engram-kg`; the import name and CLI stay `engram`). Do not install the unrelated PyPI package named `engram`.

- **macOS / Linux (`bash`/`zsh`):**

  ```bash
  python3 -m venv .venv
  source .venv/bin/activate
  pip install -e .
  pip install pytest  # optional, for running tests
  ```

- **Windows (PowerShell):**

  ```powershell
  python -m venv .venv
  .\.venv\Scripts\Activate.ps1
  pip install -e .
  pip install pytest  # optional, for running tests
  ```

  *(If PowerShell blocks `Activate.ps1`, allow local activation for the current session: `Set-ExecutionPolicy -Scope Process -ExecutionPolicy RemoteSigned`.)*

### Verify Installation

```bash
engram --version
engram --help
```

*(If running from a `uv sync` virtual environment without a global install, prefix commands with `uv run`—for example, `uv run engram --version`.)*

---

## 3. 60-Second Quickstart (Zero External Services)

First, validate the synthetic 13-node vault bundled in [`examples/demo-vault/`](examples/demo-vault/) to confirm everything works with no Docker or `qmd` installed:

```bash
engram validate --root examples/demo-vault
engram validate --file examples/demo-vault/wiki/entities/aurora-gateway.md
```

Next, initialize a fresh vault in a new directory, ingest a sample source through the Ingress Gate, and verify validation passes:

- **macOS / Linux (`bash`/`zsh`):**

  ```bash
  engram init /tmp/my-vault
  engram ingress --root /tmp/my-vault --source-uri "local://user-brief/architecture" --slug architecture --text "Aurora Gateway validates tenant ACLs in deterministic Python."
  engram validate --root /tmp/my-vault
  ```

- **Windows (PowerShell):**

  ```powershell
  engram init "$env:TEMP\my-vault"
  engram ingress --root "$env:TEMP\my-vault" --source-uri "local://user-brief/architecture" --slug architecture --text "Aurora Gateway validates tenant ACLs in deterministic Python."
  engram validate --root "$env:TEMP\my-vault"
  ```

> [!NOTE]
> `engram validate --root ...` exits `0` with `0` errors on both vaults. In `examples/demo-vault/`, three intentional warnings appear (one open `> CONFLICT:` callout and two deprecated historical nodes without `.claims/` sidecars) to demonstrate hygiene reporting.

---

## 4. Optional Services Setup

### Local Hybrid Search (`qmd`)

1. Install `qmd` globally (requires Node.js >= 22 or Bun):

   ```bash
   npm install -g @tobilu/qmd
   ```

2. Build the local hybrid search index (skipping Neo4j if Docker is not running):

   ```bash
   engram reindex --root examples/demo-vault --skip-neo4j
   ```

   Environment variables recognized by `engram reindex`:

   - `QMD_COLLECTION`: Collection name (default: `engram`).
   - `QMD_SKIP_REINDEX`: Set to `1` to skip `qmd update` and `qmd embed`.

3. Keep local embedding/reranker models warm to avoid ~19-second cold starts:

   ```bash
   qmd mcp --http --host 127.0.0.1 --daemon
   ```

   *(On Windows, omit `--daemon` if the child-process check fails.)*

> [!TIP]
> Local `*.sqlite`, `*.sqlite-*`, `*.sqlite3`, `*.db`, and `.qmd/` files are already listed in `.gitignore`. Git-tracked Markdown remains the sole source of truth.

### Graph Projection (Neo4j)

1. Configure credentials in a local `.env` file in the repository or vault root (`.env` and `.env.*` are in `.gitignore`—never commit secrets):

   ```dotenv
   NEO4J_AUTH=neo4j/engram-local
   NEO4J_HTTP_URL=http://127.0.0.1:7474
   NEO4J_DATABASE=neo4j
   ```

   Exact Neo4j environment variables read by `src/engram/neo4j_client.py` and `docker-compose.yml`:

   - `NEO4J_AUTH` (`user/password`, defaults to `neo4j/engram-local`)
   - `NEO4J_HTTP_URL` (defaults to `http://127.0.0.1:7474`)
   - `NEO4J_DATABASE` (defaults to `neo4j`)
   - `NEO4J_USER` / `NEO4J_PASSWORD` (optional overrides taking precedence over `NEO4J_AUTH`)
   - `NEO4J_SKIP_SYNC` (set to `1` to skip Neo4j sync inside `engram reindex`)

2. Start Neo4j via Docker Compose (stores data in gitignored `./.neo4j/`):

   ```bash
   docker compose up -d
   ```

3. Sync the Markdown graph deterministically (zero LLM tokens):

   ```bash
   engram sync-graph --root examples/demo-vault
   ```

4. Test one bounded traversal (`expand`) and one point-in-time query (`as-of`):

   ```bash
   engram query expand /wiki/decisions/0002-adaptive-sliding-window.md --hops 2 --root examples/demo-vault --tenant default --roles engram-reader
   engram query as-of /wiki/decisions/0001-adopt-token-bucket-limits.md --date 2026-01-20 --root examples/demo-vault --tenant default --roles engram-reader
   ```

   `--tenant` and `--roles` are required. `--root` names the Vault whose Markdown authorizes each Node, and defaults to the current directory.

5. Optionally, serve the same reads to an agent over MCP. The Tenant and roles are fixed when the server starts, and the model cannot change them:

   ```bash
   engram mcp --root examples/demo-vault --tenant default --roles engram-reader
   ```

   See [graph reads and access](docs/cli.md#graph-reads-and-access) for an MCP client configuration.

### LLM Providers (4-Eyes Review & Dreaming)

`src/engram/` itself reads **zero** LLM provider API key environment variables and makes **zero** outbound LLM HTTP calls:

- **Deterministic commands** (`engram validate`, `engram ingress`, `engram dream --no-worktree`, `engram error-book`, `engram attest`, `engram bench --baseline grep --dry-run`) run offline with no API keys.
- **4-Eyes Write Gate:** Your calling agent or orchestrator performs extraction and adversarial review using two distinct models (`extractor_model` != `reviewer_model`) and passes the resulting JSON verdict to:

  ```bash
  engram write-gate --root <vault> --candidate <file> --target </wiki/...> --review-json <verdict.json>
  ```

- **Automated Dream PRs:** Running `engram dream --open-pr` invokes the GitHub CLI (`gh pr create`), which authenticates via `gh auth login` or `GH_TOKEN`.

---

## 5. Agent Integration (OpenCode, Claude Code, Google Antigravity)

`engram integrate` is strictly opt-in, idempotent, and non-destructive. Preview exact file creations and JSON hook merges with `--dry-run` before writing anything:

```bash
engram integrate opencode --dry-run
engram integrate claude --dry-run
engram integrate antigravity --dry-run
engram integrate all --scope project --dry-run
```

Apply the integration for your platform(s) (pass `--scope user` for home-directory installation, or add `--with-git-hook` to install the detached `post-commit` reindex hook):

```bash
engram integrate all --scope project --with-git-hook
```

### What Each Integration Installs

- **Shared Root Pointer (`AGENTS.md`):** Creates a `<=15`-line behavioral pointer from `integrations/common/AGENTS.snippet.md` if `AGENTS.md` does not exist (never overwrites an existing `AGENTS.md` or `CLAUDE.md`).
- **Canonical Skills (`SKILL.md`):** Installs lazy-loaded `engram`, `engram-ingest`, `engram-validate`, and `engram-dream` skills.
- **OpenCode (`.opencode/`):** Nested `/engram/ingest`, `/engram/validate`, and `/engram/dream` (`subagent: true`) commands, `plugins/engram.js` shim calling `engram hook opencode`, and optional `opencode.example.jsonc`.
- **Claude Code (`.claude/`):** Merges `PreToolUse` (`Edit|Write`), `PostToolUse` (`Edit|Write`), and `SessionStart` (`compact`) hooks calling `engram hook claude` into `.claude/settings.json`, sets `disable-model-invocation: true` on `engram-ingest` and `engram-dream`, writes `CLAUDE.engram.md` if `CLAUDE.md` already exists, and provides `mcp.engram.example.json`.
- **Google Antigravity (`.agents/`):** Installs `.agents/rules/engram.md` (`trigger: glob`, `globs: "engram/**/*.md"`), merges `PreToolUse` and `PostToolUse` (`write_file|edit_file`) into `.agents/hooks.json`, and provides `.agents/mcp_config.example.json`.

### Multi-Tool & Team Safety Notes

- **Multi-tool repos (OpenCode + Claude Code):** Because OpenCode scans both `.agents/skills/` and `.claude/skills/` and requires unique skill names, `engram integrate` detects existing skills in `.claude/skills/` and reuses that path while skipping duplicate `SKILL.md` copies under `.agents/skills/`.
- **Team safety:** All generated hooks in `.claude/settings.json`, `.agents/hooks.json`, `.opencode/plugins/engram.js`, and `.git/hooks/post-commit` check whether `engram` is installed and exit `0` / no-op cleanly if a teammate does not have `engram` on `PATH`.

---

## 6. Development, Testing & Benchmarking

All unit and security regression tests mock Neo4j and run locally with zero containers or API keys:

```bash
pytest -v
```

*(If using `uv`, run `uv run pytest -v`.)*

Run the local control benchmark against the synthetic demo vault (`grep` baseline, dry-run mode without mutating `metrics.jsonl`):

```bash
engram bench --root examples/demo-vault --baseline grep --dry-run
```

Run `gitleaks` across repository history before opening a PR:

```bash
gitleaks detect --source . --verbose --redact
```

---

## 7. Troubleshooting

- **`engram` not found on `PATH` (especially inside GUI agents or hooks on Windows & macOS):**
  - Installing inside `.venv` only exposes `engram` when that `.venv` is activated in your current shell; GUI IDEs and hook subshells start without `.venv` active.
  - **Fix:** Install globally via `uv tool install --editable .` (ensuring `~/.local/bin` on macOS/Linux or `%USERPROFILE%\.local\bin` on Windows is in your user `PATH`), or add `.venv/bin` (macOS/Linux) / `.venv\Scripts` (Windows) to your user `PATH` and restart the IDE/terminal.
- **Neo4j container not running or port conflict:**
  - Symptom: `Neo4j unavailable (Cannot reach Neo4j at http://127.0.0.1:7474...)`.
  - **Fix:** Run `docker compose up -d` and check `docker compose ps`. If ports `7474` or `7687` are already bound by another service, update `docker-compose.yml` and set `NEO4J_HTTP_URL` accordingly. If authentication fails after changing `NEO4J_AUTH`, remove the disposable `./.neo4j/` directory and restart Neo4j.
- **`qmd` slow first query or exact match demoted by reranker:**
  - **Fix:** Run `qmd mcp --http --host 127.0.0.1 --daemon` (omit `--daemon` on Windows if child checks fail) to keep GGUF models warm in memory. If hybrid search misses an exact identifier or filename, run `engram egress --root <vault> search "<term>" --mode bm25 --tenant default --roles engram-reader`, `qmd search "<term>"`, or native `grep`.
- **Git `post-commit` hook permissions or stale index after manual edits:**
  - **Fix (macOS/Linux):** Ensure the hook is executable (`chmod +x .git/hooks/post-commit`). Check `.git/engram-reindex.log` for background reindex output, or force a fresh rebuild with `engram reindex --root <vault> --full-graph`.
