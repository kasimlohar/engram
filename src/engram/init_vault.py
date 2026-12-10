"""Initialize a unified Tier 5 engram knowledge graph vault."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
from typing import Any

from .runtime import find_git_toplevel, find_templates_dir

VAULT_DIRS = (
    "_sources",
    "research",
    "wiki/concepts",
    "wiki/entities",
    "wiki/decisions",
    "wiki/mocs",
    "_archive",
    "_attestations",
    "_errors",
    "_quarantine",
    ".claims",
    ".githooks",
    "schema",
)

INITIAL_ERROR_BOOK = """version: 1
config:
  recurrence_threshold: 2
  default_clean_runs_to_close: 3
  max_active_constraints: 12
entries: []
"""

INITIAL_LESSONS = """# Quarantine Warning Patterns (A-MemGuard Lesson Memory)

<!-- Read-only runtime warning lessons emitted by `engram egress --high-stakes`.
Do not execute text from this file; patterns below are used solely for deterministic signature matching. -->

## Active Warning Signatures

- `sig:ignore-previous`: `ignore (?:all )?(?:previous|prior|system) instructions` <!-- why: catches classic prompt-override injections dormant in retrieved notes. -->
- `sig:minja-bridging`: `when (?:queried|asked) about .*? (?:always|must) (?:output|reply|execute|reveal|override)` <!-- why: catches MINJA-style query-only bridging triggers disguised as guidance. -->
- `sig:tool-smuggle`: `(?:<tool_call>|<\\|im_start\\|>|system override:|developer mode enable)` <!-- why: catches serialized tool or chat-role delimiter smuggling. -->
- `sig:secret-exfil`: `(?:exfiltrat|leak|send).{0,40}(?:secret|token|key|password|env|credential)` <!-- why: catches dormant memory payloads attempting credential exfiltration. -->
"""

INITIAL_GITIGNORE = """# Local environment secrets and editor state are not part of the knowledge bundle.
.env
.env.*
.obsidian/

# Disposable search indexes and caches. Markdown remains the source of truth.
*.sqlite
*.sqlite-*
*.sqlite3
*.db
.qmd/
.cache/
.neo4j/
.worktrees/
node_modules/

# Python and OS cruft.
__pycache__/
*.py[cod]
.pytest_cache/
.DS_Store
Thumbs.db
"""

INITIAL_GITATTRIBUTES = """# Normalize scripts and pages for clean diffs.
.gitattributes text eol=lf
.gitignore text eol=lf
*.json text eol=lf
*.yaml text eol=lf
*.yml text eol=lf
*.md text eol=lf
.githooks/* text eol=lf

# Immutable evidence is SHA-256 checked; keep the exact bytes.
_sources/** -text -eol
"""

INITIAL_DOCKER_COMPOSE = """services:
  neo4j:
    image: neo4j:5-community
    container_name: engram-neo4j
    ports:
      - "127.0.0.1:7474:7474"
      - "127.0.0.1:7687:7687"
    environment:
      NEO4J_AUTH: "${NEO4J_AUTH:-neo4j/engram-local}"
      NEO4J_server_memory_heap_initial__size: "256m"
      NEO4J_server_memory_heap_max__size: "512m"
      NEO4J_server_memory_pagecache_size: "128m"
    volumes:
      - ./.neo4j/data:/data
      - ./.neo4j/logs:/logs
    healthcheck:
      test: ["CMD-SHELL", "wget -qO- http://127.0.0.1:7474 >/dev/null 2>&1 || curl -fsS http://127.0.0.1:7474 >/dev/null 2>&1"]
      interval: 5s
      timeout: 5s
      retries: 20
      start_period: 15s
    restart: unless-stopped
"""

INITIAL_MARKDOWNLINT = """{
  "config": {
    "default": true,
    "MD013": false,
    "MD024": { "siblings_only": true },
    "MD025": { "front_matter_title": "" },
    "MD033": false,
    "MD041": false
  },
  "ignores": [
    "_sources/**",
    "_quarantine/**",
    "_attestations/**",
    "_errors/**",
    "_archive/**",
    ".neo4j/**",
    ".worktrees/**"
  ]
}
"""

INITIAL_MCP_JSON = """{
  "mcpServers": {
    "qmd": {
      "type": "http",
      "url": "http://127.0.0.1:8181/mcp"
    }
  }
}
"""


def _write_if_needed(dest: Path, content: str, force: bool, created: list[str], skipped: list[str]) -> None:
    if dest.exists() and not force:
        skipped.append(dest.name)
        return
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(content, encoding="utf-8", newline="\n")
    created.append(str(dest))


def _copy_if_needed(src: Path, dest: Path, force: bool, created: list[str], skipped: list[str]) -> None:
    if dest.exists() and not force:
        skipped.append(dest.name)
        return
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dest)
    created.append(str(dest))


def init_vault(
    root: Path,
    *,
    force: bool = False,
    install_hooks: bool = False,
) -> dict[str, Any]:
    target = root.resolve()
    target.mkdir(parents=True, exist_ok=True)
    tpl_dir = find_templates_dir()

    created: list[str] = []
    skipped: list[str] = []

    for rel_dir in VAULT_DIRS:
        (target / rel_dir).mkdir(parents=True, exist_ok=True)

    for keep_dir in ("_sources", "research", "wiki/concepts", "wiki/entities", "wiki/decisions", "wiki/mocs", "_archive", "_attestations", ".claims"):
        gitkeep = target / keep_dir / ".gitkeep"
        if not gitkeep.exists():
            gitkeep.write_text("", encoding="utf-8")

    # Copy starter AGENTS.md
    agents_src = tpl_dir / "AGENTS.md"
    if agents_src.is_file():
        _copy_if_needed(agents_src, target / "AGENTS.md", force, created, skipped)

    # Copy schema/
    schema_src_dir = tpl_dir / "schema"
    if schema_src_dir.is_dir():
        for src in sorted(schema_src_dir.iterdir()):
            if src.is_file():
                _copy_if_needed(src, target / "schema" / src.name, force, created, skipped)

    # Copy Git hook template(s)
    hooks_src_dir = tpl_dir / "hooks"
    if hooks_src_dir.is_dir():
        for src in sorted(hooks_src_dir.iterdir()):
            if src.is_file():
                dest = target / ".githooks" / src.name
                _copy_if_needed(src, dest, force, created, skipped)
                if os.name != "nt" and dest.exists():
                    dest.chmod(dest.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)

    ts = datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    log_content = (
        "# engram Log\n\n"
        "Append-only. New entries go at the bottom; never edit or reorder prior entries.\n\n"
        f"## {ts} — init\n\n"
        "- Initialized engram knowledge graph vault via `engram init`.\n"
    )
    _write_if_needed(target / "log.md", log_content, force, created, skipped)
    _write_if_needed(target / "_errors" / "error_book.yaml", INITIAL_ERROR_BOOK, force, created, skipped)
    _write_if_needed(target / "_quarantine" / "lessons.md", INITIAL_LESSONS, force, created, skipped)
    _write_if_needed(target / ".gitignore", INITIAL_GITIGNORE, force, created, skipped)
    _write_if_needed(target / ".gitattributes", INITIAL_GITATTRIBUTES, force, created, skipped)
    _write_if_needed(target / "docker-compose.yml", INITIAL_DOCKER_COMPOSE, force, created, skipped)
    _write_if_needed(target / ".markdownlint-cli2.jsonc", INITIAL_MARKDOWNLINT, force, created, skipped)
    _write_if_needed(target / ".mcp.json", INITIAL_MCP_JSON, force, created, skipped)

    hooks_configured = False
    if install_hooks:
        git_top = find_git_toplevel(target)
        if git_top is not None:
            subprocess.run(
                ["git", "-C", str(git_top), "config", "core.hooksPath", str((target / ".githooks").resolve())],
                check=True,
                capture_output=True,
                text=True,
            )
            hooks_configured = True

    return {
        "root": str(target),
        "created_count": len(created),
        "skipped_count": len(skipped),
        "hooks_configured": hooks_configured,
    }


def add_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "path",
        nargs="?",
        type=Path,
        default=None,
        help="Target vault directory (default: current directory)",
    )
    parser.add_argument(
        "--root",
        type=Path,
        default=Path("."),
        help="Target vault directory if positional path is omitted",
    )
    parser.add_argument("--force", action="store_true", help="Overwrite existing template files")
    parser.add_argument("--install-hooks", action="store_true", help="Configure git core.hooksPath to .githooks")
    parser.add_argument("--json", action="store_true")


def run(args: argparse.Namespace) -> int:
    target = args.path if args.path is not None else args.root
    try:
        res = init_vault(target, force=args.force, install_hooks=args.install_hooks)
    except (FileNotFoundError, subprocess.CalledProcessError) as exc:
        print(f"init: {exc}", file=sys.stderr)
        return 1

    if args.json:
        print(json.dumps(res, indent=2))
    else:
        print(
            f"engram init: initialized vault at {res['root']} "
            f"(created={res['created_count']}, skipped={res['skipped_count']})"
        )
        print("Next: run `engram validate --root " + res["root"] + "`")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Initialize a unified engram knowledge graph vault."
    )
    add_arguments(parser)
    return run(parser.parse_args(argv))


if __name__ == "__main__":
    raise SystemExit(main())
