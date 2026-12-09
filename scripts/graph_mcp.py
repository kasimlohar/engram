#!/usr/bin/env python3
"""Optional zero-dependency read-only stdio MCP wrapper for graph_query.py."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import graph_query as gq
from neo4j_client import Neo4jClient, Neo4jError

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
        "description": "Shortest typed path between two bundle-relative paths in Neo4j.",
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


def _handle_tool(name: str, args: dict[str, Any], client: Neo4jClient) -> dict[str, Any]:
    if name == "graph_expand":
        return gq.run_expand(
            client,
            str(args["path"]),
            gq.parse_edge_filter(args.get("edges")),
            int(args.get("hops", 2)),
            int(args.get("limit", 25)),
        )
    if name == "graph_path":
        return gq.run_path(
            client,
            str(args["path_a"]),
            str(args["path_b"]),
            gq.parse_edge_filter(args.get("edges")),
            int(args.get("max_hops", 5)),
        )
    if name == "graph_as_of":
        return gq.run_as_of(
            client,
            str(args["path"]),
            str(args["date"]),
            gq.parse_edge_filter(args.get("edges")),
            int(args.get("hops", 2)),
            int(args.get("limit", 25)),
        )
    if name == "graph_analytics":
        return gq.run_analytics(client, int(args.get("top", 10)))
    raise KeyError(f"Unknown tool: {name}")


def main() -> int:
    client = Neo4jClient()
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
                    "serverInfo": {"name": "engram-graph", "version": "1.0.0"},
                }
            elif method == "notifications/initialized":
                continue
            elif method == "tools/list":
                result = {"tools": TOOLS}
            elif method == "tools/call":
                payload = _handle_tool(
                    params.get("name", ""), params.get("arguments") or {}, client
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
        except (ValueError, KeyError, LookupError, Neo4jError, json.JSONDecodeError) as exc:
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


if __name__ == "__main__":
    raise SystemExit(main())
