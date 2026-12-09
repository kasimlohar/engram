"""Unified engram CLI across Tiers 1-5."""

from __future__ import annotations

import argparse
import sys

from . import (
    __version__,
    attest,
    benchmark,
    compile_schema,
    dream,
    egress,
    error_book,
    export_catalog,
    graph_mcp,
    graph_query,
    ingress,
    resolve,
    scaffold,
    search,
    sync_graph,
    validate,
    write_gate,
)

COMMANDS: dict[str, tuple[str, object]] = {
    "init": ("Initialize a Tier 1-5 engram vault", scaffold.main_init),
    "upgrade": ("Non-destructively upgrade a vault to Tier 2-5", scaffold.main_upgrade),
    "validate": ("Validate frontmatter, links, hashes, claims, and AGENTS.md", validate.main),
    "lint": ("Check bundle hygiene, orphans, duplicates, and conflicts", validate.main_lint),
    "log": ("Append a structured entry to log.md", validate.main_log),
    "search": ("Search vault via qmd or built-in BM25 fallback", search.main_search),
    "index": ("Refresh search index and install post-commit hook", search.main_index),
    "sync-graph": ("Sync Markdown nodes/edges into Neo4j", sync_graph.main),
    "query": ("Bounded graph queries (expand, path, as-of, analytics)", graph_query.main),
    "resolve": ("Graph-assisted three-band entity resolution", resolve.main),
    "consolidate": ("Worktree-isolated offline consolidation", scaffold.main_consolidate),
    "mcp": ("Read-only stdio MCP server for graph_query", graph_mcp.main),
    "compile-schema": ("Compile LinkML schema to JSON Schema and SHACL", compile_schema.main),
    "ingress": ("Deterministic ingress sanitization and nonce wrapping", ingress.main),
    "write-gate": ("5-stage write gate and quarantine enforcement", write_gate.main),
    "egress": ("Code-enforced RBAC egress & high-stakes consensus", egress.main),
    "export-catalog": ("Export verified OKF v0.2 catalog bundle", export_catalog.main),
    "dream": ("Evidence-anchored offline dreaming consolidation", dream.main),
    "error-book": ("5-stage self-correction Error Book CLI", error_book.main),
    "attest": ("OKF v0.2 runtime Attested Computation receipts", attest.main),
    "merge-queue": ("Serialized multi-agent worktree merge queue", scaffold.main_merge_queue),
    "bench": ("Run no-wiki control benchmark over golden tasks", benchmark.main),
}


def main(argv: list[str] | None = None) -> int:
    raw = list(sys.argv[1:] if argv is None else argv)
    if not raw or raw[0] in ("-h", "--help"):
        parser = argparse.ArgumentParser(
            prog="engram",
            description="engram: Progressive Tier 1-5 OKF v0.2 Markdown knowledge graph CLI",
        )
        parser.add_argument("--version", action="version", version=f"engram {__version__}")
        sub = parser.add_subparsers(dest="command")
        for name, (help_text, _) in COMMANDS.items():
            sub.add_parser(name, help=help_text)
        parser.print_help()
        return 0

    if raw[0] in ("-V", "--version"):
        print(f"engram {__version__}")
        return 0

    cmd, rest = raw[0], raw[1:]
    if cmd not in COMMANDS:
        print(f"engram: unknown command {cmd!r}. Run 'engram --help' for available commands.", file=sys.stderr)
        return 2

    _, handler = COMMANDS[cmd]
    return int(handler(rest))  # type: ignore[operator]


if __name__ == "__main__":
    raise SystemExit(main())
