"""Optional zero-dependency read-only stdio MCP server for graph reads through Egress.

The Tenant and roles are fixed when the server starts. They are never tool arguments, because the
model must not choose its own access.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from typing import Any

from . import __version__
from . import graph_query as gq
from .neo4j_client import Neo4jError

TOOLS = [
    {
        "name": "graph_expand",
        "description": "Bounded multi-hop neighborhood traversal (1..3 hops) over Neo4j Document graph.",
        "annotations": {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True},
        "inputSchema": {
            "type": "object",
            "properties": {
                "path": {"type": "string"},
                "edges": {"type": "string", "default": ""},
                "hops": {"type": "integer", "minimum": 1, "maximum": 3, "default": 2},
                "limit": {"type": "integer", "minimum": 1, "maximum": 100, "default": 25},
            },
            "required": ["path"],
        },
    },
    {
        "name": "graph_path",
        "description": "Shortest typed path between two vault-relative paths in Neo4j.",
        "annotations": {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True},
        "inputSchema": {
            "type": "object",
            "properties": {
                "path_a": {"type": "string"},
                "path_b": {"type": "string"},
                "edges": {"type": "string", "default": ""},
                "max_hops": {"type": "integer", "minimum": 1, "maximum": 5, "default": 5},
            },
            "required": ["path_a", "path_b"],
        },
    },
    {
        "name": "graph_as_of",
        "description": "Point-in-time subgraph at an ISO-8601 date filtering valid_from/valid_to.",
        "annotations": {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True},
        "inputSchema": {
            "type": "object",
            "properties": {
                "path": {"type": "string"},
                "date": {"type": "string"},
                "edges": {"type": "string", "default": ""},
                "hops": {"type": "integer", "minimum": 1, "maximum": 3, "default": 2},
                "limit": {"type": "integer", "minimum": 1, "maximum": 100, "default": 25},
            },
            "required": ["path", "date"],
        },
    },
    {
        "name": "graph_analytics",
        "description": "Report hub nodes, connected clusters, and asymmetric contradictions/supersessions.",
        "annotations": {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True},
        "inputSchema": {
            "type": "object",
            "properties": {
                "top": {"type": "integer", "minimum": 1, "maximum": 50, "default": 10},
            },
        },
    },
]


def _handle_tool(
    name: str, args: dict[str, Any], root: Path, tenant: str, roles: set[str]
) -> dict[str, Any]:
    if name == "graph_expand":
        return gq.read_through_egress(
            root,
            "expand",
            tenant,
            roles,
            path=str(args["path"]),
            edges=args.get("edges") or "",
            hops=int(args.get("hops", 2)),
            limit=int(args.get("limit", 25)),
        )
    if name == "graph_path":
        return gq.read_through_egress(
            root,
            "path",
            tenant,
            roles,
            path=str(args["path_a"]),
            path_b=str(args["path_b"]),
            edges=args.get("edges") or "",
            hops=int(args.get("max_hops", 5)),
        )
    if name == "graph_as_of":
        return gq.read_through_egress(
            root,
            "as-of",
            tenant,
            roles,
            path=str(args["path"]),
            iso_date=str(args["date"]),
            edges=args.get("edges") or "",
            hops=int(args.get("hops", 2)),
            limit=int(args.get("limit", 25)),
        )
    if name == "graph_analytics":
        return gq.read_through_egress(
            root, "analytics", tenant, roles, top=int(args.get("top", 10))
        )
    raise KeyError(f"Unknown tool: {name}")


def add_arguments(parser: argparse.ArgumentParser) -> None:
    gq.add_caller_arguments(parser)


def run(args: argparse.Namespace) -> int:
    root = gq.resolve_vault(args.root, "mcp")
    if root is None:
        return 2
    for raw_line in sys.stdin:
        line = raw_line.strip()
        if not line:
            continue
        req_id = None
        try:
            msg = json.loads(line)
            req_id = msg.get("id")
            method = msg.get("method")
            params = msg.get("params") or {}
            if method == "initialize":
                result = {
                    "protocolVersion": "2024-11-05",
                    "capabilities": {"tools": {}},
                    "serverInfo": {"name": "engram-graph", "version": __version__},
                }
            elif method == "notifications/initialized":
                continue
            elif method == "tools/list":
                result = {"tools": TOOLS}
            elif method == "tools/call":
                payload = _handle_tool(
                    params.get("name", ""), params.get("arguments") or {}, root, args.tenant, args.roles
                )
                result = {
                    "content": [{"type": "text", "text": json.dumps(payload, indent=2)}],
                    "isError": False,
                }
            else:
                if req_id is None:
                    continue
                raise ValueError(f"Unsupported method: {method}")
            if req_id is not None:
                sys.stdout.write(json.dumps({"jsonrpc": "2.0", "id": req_id, "result": result}) + "\n")
                sys.stdout.flush()
        except (ValueError, LookupError, Neo4jError, OSError) as exc:
            if req_id is not None:
                sys.stdout.write(
                    json.dumps(
                        {
                            "jsonrpc": "2.0",
                            "id": req_id,
                            "error": {"code": -32000, "message": str(exc)},
                        }
                    )
                    + "\n"
                )
                sys.stdout.flush()
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Read-only stdio MCP server for engram graph reads through Egress."
    )
    add_arguments(parser)
    return run(parser.parse_args(argv))


if __name__ == "__main__":
    raise SystemExit(main())
