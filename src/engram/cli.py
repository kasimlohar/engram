"""Unified CLI entrypoint for engram."""

from __future__ import annotations

import argparse
from typing import Sequence

from . import __version__
from . import attest
from . import benchmark
from . import compile_schema
from . import consolidate
from . import dream
from . import egress
from . import error_book
from . import export_catalog
from . import graph_mcp
from . import graph_query
from . import hook
from . import ingress
from . import init_vault
from . import integrate
from . import merge_queue
from . import reindex
from . import resolve
from . import sync_graph
from . import validate
from . import write_gate


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="engram",
        description="Git-backed, OKF v0.2-compatible Markdown knowledge graph for AI agents.",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"engram {__version__}",
    )
    sub = parser.add_subparsers(dest="subcommand", required=True)

    init_vault.add_arguments(sub.add_parser("init", help="Initialize a new engram vault"))
    validate.add_arguments(sub.add_parser("validate", help="Validate frontmatter, links, hashes, .claims/, and AGENTS.md"))
    reindex.add_arguments(sub.add_parser("reindex", help="Refresh disposable qmd index and Neo4j graph projection"))
    sync_graph.add_arguments(sub.add_parser("sync-graph", help="Sync Markdown graph deterministically into Neo4j"))
    graph_query.add_arguments(sub.add_parser("query", help="Run bounded Neo4j graph queries (expand, path, as-of, analytics)"))
    ingress.add_arguments(sub.add_parser("ingress", help="Sanitize, redact, allowlist-check, and nonce-wrap external inputs"))
    write_gate.add_arguments(sub.add_parser("write-gate", help="Enforce 5-stage write gate and quarantine checks"))
    egress.add_arguments(sub.add_parser("egress", help="RBAC-checked read/search/graph egress with A-MemGuard consensus"))
    dream.add_arguments(sub.add_parser("dream", help="[experimental] Run evidence-anchored offline dreaming consolidation"))
    error_book.add_arguments(sub.add_parser("error-book", help="[experimental] Manage the 5-stage Error Book constraint loop"))
    attest.add_arguments(sub.add_parser("attest", help="[experimental] Record or verify OKF v0.2 Attested Computation receipts"))
    merge_queue.add_arguments(sub.add_parser("merge-queue", help="[experimental] Run serialized multi-agent worktree merge queue"))
    export_catalog.add_arguments(sub.add_parser("export-catalog", help="Export verified OKF v0.2 Nodes as a portable catalog bundle"))
    benchmark.add_arguments(sub.add_parser("bench", help="[experimental] Run continuous no-wiki control benchmark"))
    resolve.add_arguments(sub.add_parser("resolve", help="Run graph-assisted entity resolution"))
    consolidate.add_arguments(sub.add_parser("consolidate", help="[experimental] Run isolated Git worktree consolidation"))
    compile_schema.add_arguments(sub.add_parser("compile-schema", help="Compile schema/engram.yaml into JSON Schema and SHACL"))
    hook.add_arguments(sub.add_parser("hook", help="Handle agent pre-write, post-write, and compact lifecycle hooks"))
    integrate.add_arguments(sub.add_parser("integrate", help="Non-destructive installer for OpenCode, Claude Code, and Antigravity"))
    graph_mcp.add_arguments(sub.add_parser("mcp", help="[experimental] Run read-only stdio MCP server for Neo4j graph queries"))

    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(list(argv) if argv is not None else None)
    cmd = args.subcommand

    if cmd == "init":
        return init_vault.run(args)
    if cmd == "validate":
        return validate.run(args)
    if cmd == "reindex":
        return reindex.run(args)
    if cmd == "sync-graph":
        return sync_graph.run(args)
    if cmd == "query":
        return graph_query.run(args, parser)
    if cmd == "ingress":
        return ingress.run(args)
    if cmd == "write-gate":
        return write_gate.run(args, parser)
    if cmd == "egress":
        return egress.run(args)
    if cmd == "dream":
        return dream.run(args)
    if cmd == "error-book":
        return error_book.run(args)
    if cmd == "attest":
        return attest.run(args, parser)
    if cmd == "merge-queue":
        return merge_queue.run(args)
    if cmd == "export-catalog":
        return export_catalog.run(args)
    if cmd == "bench":
        return benchmark.run(args)
    if cmd == "resolve":
        return resolve.run(args)
    if cmd == "consolidate":
        return consolidate.run(args)
    if cmd == "compile-schema":
        return compile_schema.run(args)
    if cmd == "hook":
        return hook.run(args)
    if cmd == "integrate":
        return integrate.run(args)
    if cmd == "mcp":
        return graph_mcp.run(args)

    parser.error(f"Unknown subcommand: {cmd}")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
