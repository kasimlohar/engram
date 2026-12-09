#!/usr/bin/env python3
"""Bounded graph-query CLI over engram's disposable Neo4j projection.

Subcommands:
  expand <path> --edges <types> --hops <1..3>
  path <path_a> <path_b>
  as-of <path> --date <ISO-8601>
  analytics
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict, deque
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from neo4j_client import Neo4jClient, Neo4jError
import validate as v

DEFAULT_DOC_EDGES = (
    "DEPENDS_ON",
    "SUPERSEDES",
    "CONTRADICTS",
    "RELATED",
    "LINKS_TO",
    "SAME_AS",
    "DIFFERENT_FROM",
)
ALL_ALLOWED_EDGES = DEFAULT_DOC_EDGES + ("CITES",)
MAX_HOPS = 3
MAX_PATH_HOPS = 5
MAX_LIMIT = 100


def normalize_bundle_path(raw: str) -> str:
    cleaned = raw.strip()
    if not cleaned.startswith("/"):
        cleaned = "/" + cleaned
    return cleaned


def parse_edge_filter(raw: str | None) -> list[str]:
    if not raw or not raw.strip():
        return list(DEFAULT_DOC_EDGES)
    tokens = [part.strip().upper() for part in raw.split(",") if part.strip()]
    if not tokens or "ALL" in tokens:
        return list(ALL_ALLOWED_EDGES)
    invalid = [tok for tok in tokens if tok not in ALL_ALLOWED_EDGES]
    if invalid:
        raise ValueError(
            f"Unsupported edge type(s): {', '.join(invalid)}. "
            f"Allowed: {', '.join(ALL_ALLOWED_EDGES)}, ALL"
        )
    # Deduplicate preserving order
    return list(dict.fromkeys(tokens))


def check_bounds(value: int, low: int, high: int, name: str) -> int:
    if value < low or value > high:
        raise ValueError(f"{name} must be between {low} and {high}; got {value}")
    return value


def _rbac_clause(var: str) -> str:
    return (
        f"(NOT ({var}:Document) OR ("
        f"($tenant IS NULL OR {var}.tenant = $tenant) "
        f"AND ($roles IS NULL OR ANY(role IN coalesce({var}.acl, []) WHERE role IN $roles))"
        f"))"
    )


def _ensure_doc_exists(
    client: Neo4jClient,
    path: str,
    tenant: str | None = None,
    roles: list[str] | None = None,
) -> dict[str, Any]:
    rows = client.query(
        """
        MATCH (d:Document {path: $path})
        WHERE ($tenant IS NULL OR d.tenant = $tenant)
          AND ($roles IS NULL OR ANY(role IN coalesce(d.acl, []) WHERE role IN $roles))
        RETURN d.path AS path,
               coalesce(d.title, d.path) AS title,
               coalesce(d.type, '') AS type,
               coalesce(d.status, '') AS status,
               coalesce(d.trust_tier, '') AS trust_tier,
               coalesce(d.tenant, 'default') AS tenant,
               coalesce(d.acl, []) AS acl,
               d.valid_from AS valid_from,
               d.valid_to AS valid_to
        """,
        {"path": path, "tenant": tenant, "roles": roles},
    )
    if not rows:
        raise LookupError(f"Document not found or access denied in Neo4j: {path}")
    return rows[0]


def run_expand(
    client: Neo4jClient,
    path: str,
    edge_types: list[str],
    hops: int,
    limit: int,
    tenant: str | None = None,
    roles: list[str] | None = None,
) -> dict[str, Any]:
    path = normalize_bundle_path(path)
    hops = check_bounds(hops, 1, MAX_HOPS, "--hops")
    limit = check_bounds(limit, 1, MAX_LIMIT, "--limit")
    anchor = _ensure_doc_exists(client, path, tenant=tenant, roles=roles)
    node_guard = _rbac_clause("n")

    rows = client.query(
        f"""
        MATCH (start:Document {{path: $path}})
        MATCH p = (start)-[rels*1..{hops}]-(neighbor)
        WHERE ALL(r IN rels WHERE type(r) IN $edge_types)
          AND ALL(n IN nodes(p) WHERE {node_guard})
          AND (neighbor:Document OR neighbor:Source OR neighbor:Resource)
          AND neighbor.path <> $path
        WITH neighbor, p
        ORDER BY length(p) ASC
        WITH neighbor, collect(p)[0] AS sp
        RETURN neighbor.path AS path,
               labels(neighbor)[0] AS label,
               coalesce(neighbor.title, neighbor.path) AS title,
               coalesce(neighbor.type, '') AS type,
               coalesce(neighbor.status, '') AS status,
               coalesce(neighbor.trust_tier, '') AS trust_tier,
               coalesce(neighbor.tenant, '') AS tenant,
               length(sp) AS hops,
               [r IN relationships(sp) | {{
                 type: type(r),
                 from: startNode(r).path,
                 to: endNode(r).path,
                 valid_from: r.valid_from,
                 valid_to: r.valid_to
               }}] AS chain
        ORDER BY hops ASC, path ASC
        LIMIT $limit
        """,
        {
            "path": path,
            "edge_types": edge_types,
            "limit": limit,
            "tenant": tenant,
            "roles": roles,
        },
    )
    return {
        "anchor": anchor,
        "hops": hops,
        "edge_types": edge_types,
        "limit": limit,
        "count": len(rows),
        "neighbors": rows,
    }


def run_path(
    client: Neo4jClient,
    path_a: str,
    path_b: str,
    edge_types: list[str],
    max_hops: int,
    tenant: str | None = None,
    roles: list[str] | None = None,
) -> dict[str, Any]:
    path_a = normalize_bundle_path(path_a)
    path_b = normalize_bundle_path(path_b)
    max_hops = check_bounds(max_hops, 1, MAX_PATH_HOPS, "--max-hops")
    _ensure_doc_exists(client, path_a, tenant=tenant, roles=roles)
    node_guard = _rbac_clause("n")

    rows = client.query(
        f"""
        MATCH (a:Document {{path: $a}}), (b {{path: $b}})
        WHERE (b:Document OR b:Source OR b:Resource)
          AND { _rbac_clause('b') }
        MATCH p = shortestPath((a)-[r*1..{max_hops}]-(b))
        WHERE ALL(rel IN r WHERE type(rel) IN $edge_types)
          AND ALL(n IN nodes(p) WHERE {node_guard})
        RETURN [n IN nodes(p) | {{
                 path: n.path,
                 title: coalesce(n.title, n.path),
                 label: labels(n)[0]
               }}] AS nodes,
               [rel IN relationships(p) | {{
                 type: type(rel),
                 from: startNode(rel).path,
                 to: endNode(rel).path,
                 valid_from: rel.valid_from,
                 valid_to: rel.valid_to
               }}] AS edges,
               length(p) AS hops
        LIMIT 1
        """,
        {
            "a": path_a,
            "b": path_b,
            "edge_types": edge_types,
            "tenant": tenant,
            "roles": roles,
        },
    )
    if not rows:
        return {
            "from": path_a,
            "to": path_b,
            "max_hops": max_hops,
            "edge_types": edge_types,
            "found": False,
            "hops": None,
            "nodes": [],
            "edges": [],
        }
    hit = rows[0]
    return {
        "from": path_a,
        "to": path_b,
        "max_hops": max_hops,
        "edge_types": edge_types,
        "found": True,
        "hops": hit["hops"],
        "nodes": hit["nodes"],
        "edges": hit["edges"],
    }


def run_as_of(
    client: Neo4jClient,
    path: str,
    iso_date: str,
    edge_types: list[str],
    hops: int,
    limit: int,
    tenant: str | None = None,
    roles: list[str] | None = None,
) -> dict[str, Any]:
    path = normalize_bundle_path(path)
    hops = check_bounds(hops, 1, MAX_HOPS, "--hops")
    limit = check_bounds(limit, 1, MAX_LIMIT, "--limit")
    parsed_dt = v.parse_time(iso_date)
    if parsed_dt is None:
        raise ValueError(f"Invalid ISO-8601 date/timestamp: {iso_date!r}")
    as_of_iso = parsed_dt.isoformat().replace("+00:00", "Z")

    anchor = _ensure_doc_exists(client, path, tenant=tenant, roles=roles)
    anchor_status_rows = client.query(
        """
        MATCH (d:Document {path: $path})
        RETURN (d.valid_from IS NULL OR datetime(d.valid_from) <= datetime($as_of))
           AND (d.valid_to IS NULL OR datetime(d.valid_to) > datetime($as_of)) AS active
        """,
        {"path": path, "as_of": as_of_iso},
    )
    anchor_active = bool(anchor_status_rows and anchor_status_rows[0]["active"])
    node_guard = _rbac_clause("n")

    rows = client.query(
        f"""
        MATCH (start:Document {{path: $path}})
        WHERE (start.valid_from IS NULL OR datetime(start.valid_from) <= datetime($as_of))
          AND (start.valid_to IS NULL OR datetime(start.valid_to) > datetime($as_of))
        MATCH p = (start)-[rels*1..{hops}]-(neighbor)
        WHERE ALL(r IN rels WHERE
                type(r) IN $edge_types
                AND (r.valid_from IS NULL OR datetime(r.valid_from) <= datetime($as_of))
                AND (r.valid_to IS NULL OR datetime(r.valid_to) > datetime($as_of))
              )
          AND ALL(n IN nodes(p) WHERE
                (n.valid_from IS NULL OR datetime(n.valid_from) <= datetime($as_of))
                AND (n.valid_to IS NULL OR datetime(n.valid_to) > datetime($as_of))
                AND {node_guard}
              )
          AND (neighbor:Document OR neighbor:Source OR neighbor:Resource)
          AND neighbor.path <> $path
        WITH neighbor, p
        ORDER BY length(p) ASC
        WITH neighbor, collect(p)[0] AS sp
        RETURN neighbor.path AS path,
               labels(neighbor)[0] AS label,
               coalesce(neighbor.title, neighbor.path) AS title,
               coalesce(neighbor.type, '') AS type,
               coalesce(neighbor.status, '') AS status,
               neighbor.valid_from AS valid_from,
               neighbor.valid_to AS valid_to,
               length(sp) AS hops,
               [r IN relationships(sp) | {{
                 type: type(r),
                 from: startNode(r).path,
                 to: endNode(r).path,
                 valid_from: r.valid_from,
                 valid_to: r.valid_to
               }}] AS chain
        ORDER BY hops ASC, path ASC
        LIMIT $limit
        """,
        {
            "path": path,
            "as_of": as_of_iso,
            "edge_types": edge_types,
            "limit": limit,
            "tenant": tenant,
            "roles": roles,
        },
    )
    return {
        "anchor": {**anchor, "active_as_of": anchor_active},
        "as_of": as_of_iso,
        "hops": hops,
        "edge_types": edge_types,
        "limit": limit,
        "count": len(rows),
        "neighbors": rows,
    }


def run_analytics(
    client: Neo4jClient,
    top: int = 10,
    tenant: str | None = None,
    roles: list[str] | None = None,
) -> dict[str, Any]:
    top = check_bounds(top, 1, 50, "--top")
    docs = client.query(
        """
        MATCH (d:Document)
        WHERE ($tenant IS NULL OR d.tenant = $tenant)
          AND ($roles IS NULL OR ANY(role IN coalesce(d.acl, []) WHERE role IN $roles))
        RETURN d.path AS path,
               coalesce(d.title, d.path) AS title,
               coalesce(d.type, '') AS type,
               coalesce(d.status, '') AS status,
               d.valid_from AS valid_from,
               d.valid_to AS valid_to
        ORDER BY d.path ASC
        """,
        {"tenant": tenant, "roles": roles},
    )
    rels = client.query(
        """
        MATCH (a:Document)-[r]->(b:Document)
        WHERE type(r) <> 'HAS_SECTION'
          AND ($tenant IS NULL OR (a.tenant = $tenant AND b.tenant = $tenant))
          AND ($roles IS NULL OR (
            ANY(role IN coalesce(a.acl, []) WHERE role IN $roles)
            AND ANY(role IN coalesce(b.acl, []) WHERE role IN $roles)
          ))
        RETURN a.path AS src,
               b.path AS dst,
               type(r) AS rel_type,
               r.valid_from AS valid_from,
               r.valid_to AS valid_to
        """,
        {"tenant": tenant, "roles": roles},
    )

    doc_map = {d["path"]: d for d in docs}
    in_deg: dict[str, int] = defaultdict(int)
    out_deg: dict[str, int] = defaultdict(int)
    adj: dict[str, set[str]] = {p: set() for p in doc_map}

    contradict_pairs: set[tuple[str, str]] = set()
    supersedes_edges: list[tuple[str, str]] = []
    supersede_targets: dict[str, list[str]] = defaultdict(list)
    same_as_pairs: set[tuple[str, str]] = set()
    diff_from_pairs: set[tuple[str, str]] = set()

    for r in rels:
        src, dst, rtype = r["src"], r["dst"], r["rel_type"]
        if src == dst:
            continue
        out_deg[src] += 1
        in_deg[dst] += 1
        adj.setdefault(src, set()).add(dst)
        adj.setdefault(dst, set()).add(src)
        if rtype == "CONTRADICTS":
            contradict_pairs.add((src, dst))
        elif rtype == "SUPERSEDES":
            supersedes_edges.append((src, dst))
            supersede_targets[dst].append(src)
        elif rtype == "SAME_AS":
            same_as_pairs.add((src, dst))
        elif rtype == "DIFFERENT_FROM":
            diff_from_pairs.add((src, dst))

    n_docs = len(doc_map)
    denom = max(1, n_docs - 1)
    hubs = []
    for path, meta in doc_map.items():
        ind = in_deg[path]
        outd = out_deg[path]
        tot = ind + outd
        hubs.append(
            {
                "path": path,
                "title": meta["title"],
                "type": meta["type"],
                "status": meta["status"],
                "in_degree": ind,
                "out_degree": outd,
                "total_degree": tot,
                "centrality": round(tot / denom, 4),
            }
        )
    hubs.sort(key=lambda item: (-item["total_degree"], -item["in_degree"], item["path"]))

    visited: set[str] = set()
    clusters: list[list[str]] = []
    for start in sorted(doc_map):
        if start in visited:
            continue
        comp: list[str] = []
        queue = deque([start])
        visited.add(start)
        while queue:
            cur = queue.popleft()
            comp.append(cur)
            for nxt in sorted(adj.get(cur, ())):
                if nxt not in visited:
                    visited.add(nxt)
                    queue.append(nxt)
        clusters.append(sorted(comp))
    clusters.sort(key=lambda c: (-len(c), c[0]))

    asymmetric_contradictions = [
        {"from": src, "to": dst}
        for src, dst in sorted(contradict_pairs)
        if (dst, src) not in contradict_pairs
    ]
    asymmetric_same_as = [
        {"from": src, "to": dst}
        for src, dst in sorted(same_as_pairs)
        if (dst, src) not in same_as_pairs
    ]
    asymmetric_different_from = [
        {"from": src, "to": dst}
        for src, dst in sorted(diff_from_pairs)
        if (dst, src) not in diff_from_pairs
    ]

    supersession_issues: list[dict[str, str]] = []
    for src, dst in sorted(supersedes_edges):
        target_meta = doc_map.get(dst, {})
        if target_meta.get("status") not in ("deprecated", "archived"):
            supersession_issues.append(
                {
                    "kind": "target_not_deprecated",
                    "from": src,
                    "to": dst,
                    "detail": f"target status is {target_meta.get('status')!r}",
                }
            )
    for dst, srcs in sorted(supersede_targets.items()):
        if len(srcs) > 1:
            supersession_issues.append(
                {
                    "kind": "multiple_supersessors",
                    "to": dst,
                    "from": ", ".join(sorted(srcs)),
                    "detail": f"superseded by {len(srcs)} documents",
                }
            )

    return {
        "document_count": n_docs,
        "document_edge_count": len(rels),
        "top_hubs": hubs[:top],
        "cluster_count": len(clusters),
        "clusters": [
            {"size": len(c), "members": c} for c in clusters
        ],
        "asymmetric_contradictions": asymmetric_contradictions,
        "supersession_issues": supersession_issues,
        "asymmetric_same_as": asymmetric_same_as,
        "asymmetric_different_from": asymmetric_different_from,
    }


def _format_chain(chain: list[dict[str, Any]]) -> str:
    return " | ".join(
        f"{edge['from']} -[:{edge['type']}]-> {edge['to']}" for edge in chain
    )


def _print_text(subcommand: str, data: dict[str, Any]) -> None:
    if subcommand == "expand":
        anchor = data["anchor"]
        print(
            f"expand {anchor['path']} ({anchor['type']}, {anchor['status']}) "
            f"[hops<={data['hops']}, limit={data['limit']}]: {data['count']} neighbor(s)"
        )
        for item in data["neighbors"]:
            print(
                f"  [{item['hops']}] {item['path']} ({item['label']}/{item['type']}): "
                f"{_format_chain(item['chain'])}"
            )
    elif subcommand == "path":
        if not data["found"]:
            print(f"No path within {data['max_hops']} hops between {data['from']} and {data['to']}")
            return
        print(f"Shortest path ({data['hops']} hop(s)): {data['from']} -> {data['to']}")
        for edge in data["edges"]:
            print(f"  {edge['from']} -[:{edge['type']}]-> {edge['to']}")
    elif subcommand == "as-of":
        anchor = data["anchor"]
        state = "ACTIVE" if anchor["active_as_of"] else "INACTIVE/EXPIRED"
        print(
            f"as-of {data['as_of']} for {anchor['path']} [{state}, "
            f"valid_from={anchor.get('valid_from')}, valid_to={anchor.get('valid_to')}]: "
            f"{data['count']} active neighbor(s)"
        )
        for item in data["neighbors"]:
            print(
                f"  [{item['hops']}] {item['path']} (valid_from={item.get('valid_from')}, "
                f"valid_to={item.get('valid_to')}): {_format_chain(item['chain'])}"
            )
    elif subcommand == "analytics":
        print(
            f"engram graph analytics: {data['document_count']} Document(s), "
            f"{data['document_edge_count']} Document-to-Document edge(s), "
            f"{data['cluster_count']} cluster(s)"
        )
        print("Top hubs:")
        for hub in data["top_hubs"]:
            print(
                f"  {hub['path']} — deg={hub['total_degree']} "
                f"(in={hub['in_degree']}, out={hub['out_degree']}, "
                f"centrality={hub['centrality']})"
            )
        print("Clusters:")
        for idx, cluster in enumerate(data["clusters"], start=1):
            preview = ", ".join(cluster["members"][:5])
            suffix = " ..." if cluster["size"] > 5 else ""
            print(f"  Cluster {idx} (size={cluster['size']}): {preview}{suffix}")
        print(
            f"Asymmetries: {len(data['asymmetric_contradictions'])} contradiction(s), "
            f"{len(data['supersession_issues'])} supersession issue(s), "
            f"{len(data['asymmetric_same_as'])} same_as, "
            f"{len(data['asymmetric_different_from'])} different_from"
        )
        for c in data["asymmetric_contradictions"]:
            print(f"  CONTRADICTS (asymmetric): {c['from']} -> {c['to']}")
        for s in data["supersession_issues"]:
            print(f"  SUPERSEDES ({s['kind']}): {s['from']} -> {s['to']} ({s['detail']})")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Bounded Neo4j graph queries for engram."
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_exp = sub.add_parser("expand", help="Bounded multi-hop neighborhood traversal")
    p_exp.add_argument("path", help="Bundle-relative path of starting Document")
    p_exp.add_argument("--edges", default="", help="Comma-separated edge types or ALL")
    p_exp.add_argument("--hops", type=int, default=2, help="Max hops (1..3)")
    p_exp.add_argument("--limit", type=int, default=25, help="Max results (1..100)")
    p_exp.add_argument("--json", action="store_true", help="Emit JSON")

    p_path = sub.add_parser("path", help="Shortest path across typed relationships")
    p_path.add_argument("path_a", help="Source Document path")
    p_path.add_argument("path_b", help="Target path")
    p_path.add_argument("--edges", default="", help="Comma-separated edge types or ALL")
    p_path.add_argument("--max-hops", type=int, default=5, help="Max hops (1..5)")
    p_path.add_argument("--json", action="store_true", help="Emit JSON")

    p_asof = sub.add_parser("as-of", help="Point-in-time subgraph filtered by valid_from/valid_to")
    p_asof.add_argument("path", help="Anchor Document path")
    p_asof.add_argument("--date", required=True, help="ISO-8601 date or timestamp")
    p_asof.add_argument("--edges", default="", help="Comma-separated edge types or ALL")
    p_asof.add_argument("--hops", type=int, default=2, help="Max hops (1..3)")
    p_asof.add_argument("--limit", type=int, default=25, help="Max results (1..100)")
    p_asof.add_argument("--json", action="store_true", help="Emit JSON")

    p_ana = sub.add_parser("analytics", help="Hubs, clusters, and asymmetric contradictions/supersessions")
    p_ana.add_argument("--top", type=int, default=10, help="Top N hub nodes (1..50)")
    p_ana.add_argument("--json", action="store_true", help="Emit JSON")

    for p_sub in (p_exp, p_path, p_asof, p_ana):
        p_sub.add_argument("--tenant", default=None, help="Filter Document nodes by tenant")
        p_sub.add_argument("--roles", default=None, help="Comma-separated caller ACL roles")

    return parser


def _parse_roles(raw: str | None) -> list[str] | None:
    if not raw or not raw.strip():
        return None
    roles = [r.strip() for r in raw.split(",") if r.strip()]
    return roles or None


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    client = Neo4jClient()
    tenant = args.tenant.strip() if args.tenant else None
    roles = _parse_roles(args.roles)

    try:
        if args.command == "expand":
            result = run_expand(
                client,
                args.path,
                parse_edge_filter(args.edges),
                args.hops,
                args.limit,
                tenant=tenant,
                roles=roles,
            )
        elif args.command == "path":
            result = run_path(
                client,
                args.path_a,
                args.path_b,
                parse_edge_filter(args.edges),
                args.max_hops,
                tenant=tenant,
                roles=roles,
            )
        elif args.command == "as-of":
            result = run_as_of(
                client,
                args.path,
                args.date,
                parse_edge_filter(args.edges),
                args.hops,
                args.limit,
                tenant=tenant,
                roles=roles,
            )
        elif args.command == "analytics":
            result = run_analytics(client, args.top, tenant=tenant, roles=roles)
        else:
            parser.error(f"Unknown command: {args.command}")
            return 2
    except (ValueError, LookupError) as exc:
        print(f"graph_query: {exc}", file=sys.stderr)
        return 2
    except Neo4jError as exc:
        print(f"graph_query: {exc}", file=sys.stderr)
        return 1

    if getattr(args, "json", False):
        print(json.dumps(result, indent=2))
    else:
        _print_text(args.command, result)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
