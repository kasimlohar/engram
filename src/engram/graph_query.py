"""Bounded graph-query CLI over engram's disposable Neo4j projection.

The ``run_*`` functions trust the Projection's copy of each Node's Tenant and ACL, which may be
stale. Anything that shows results to an agent must call ``read_through_egress`` instead.
"""

from __future__ import annotations

import argparse
from collections import defaultdict, deque
import json
from pathlib import Path
import sys
from typing import Any, Callable

from . import validate as v
from .neo4j_client import Neo4jClient, Neo4jError
from .runtime import neo4j_setup_hint, print_hint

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
    return list(dict.fromkeys(tokens))


def check_bounds(value: int, low: int, high: int, name: str) -> int:
    if value < low or value > high:
        raise ValueError(f"{name} must be between {low} and {high}; got {value}")
    return value


def _rbac_clause(var: str) -> str:
    # Only engram-admin may see Source and Resource nodes. Excluding them here, and not only at
    # Egress, lets a shortest path go around them instead of being denied because of them.
    return (
        f"(({var}:Document "
        f"AND ($tenant IS NULL OR {var}.tenant = $tenant) "
        f"AND ($roles IS NULL OR ANY(role IN coalesce({var}.acl, []) WHERE role IN $roles))) "
        f"OR (NOT ({var}:Document) AND ($roles IS NULL OR 'engram-admin' IN $roles)))"
    )


def _not_found(path: str) -> LookupError:
    return LookupError(f"Document not found or access denied in Neo4j: {path}")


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
        raise _not_found(path)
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


def no_path(path_a: str, path_b: str, edge_types: list[str], max_hops: int) -> dict[str, Any]:
    """The one answer for no route, a missing Node and a denied Node, so it hints at none of them."""
    return {
        "from": normalize_bundle_path(path_a),
        "to": normalize_bundle_path(path_b),
        "max_hops": max_hops,
        "edge_types": edge_types,
        "found": False,
        "hops": None,
        "nodes": [],
        "edges": [],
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
    start = _ensure_doc_exists(client, path_a, tenant=tenant, roles=roles)
    if path_a == path_b:  # Neo4j's shortestPath raises an error when both ends are the same.
        return {
            **no_path(path_a, path_b, edge_types, max_hops),
            "found": True,
            "hops": 0,
            "nodes": [{"path": path_a, "title": start["title"], "label": "Document"}],
        }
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
        return no_path(path_a, path_b, edge_types, max_hops)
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
    visible: Callable[[str], bool] | None = None,
) -> dict[str, Any]:
    """Report hubs, clusters and asymmetries over the Nodes that ``visible`` accepts."""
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

    doc_map = {d["path"]: d for d in docs if visible is None or visible(d["path"])}
    rels = [r for r in rels if r["src"] in doc_map and r["dst"] in doc_map]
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


def _tenant_arg(raw: str) -> str:
    tenant = raw.strip()
    if not tenant:
        raise argparse.ArgumentTypeError("must name a Tenant")
    return tenant


def _roles_arg(raw: str) -> set[str]:
    roles = {role.strip() for role in raw.split(",") if role.strip()}
    if not roles:
        raise argparse.ArgumentTypeError("must include at least one role")
    return roles


def add_caller_arguments(parser: argparse.ArgumentParser, root_default: Any = v.DEFAULT_ROOT) -> None:
    """Add the flags that say which Vault to read and on whose behalf."""
    parser.add_argument(
        "--root",
        type=Path,
        default=root_default,
        help="Vault whose Markdown authorizes every Node returned (default: current directory)",
    )
    parser.add_argument("--tenant", type=_tenant_arg, required=True, help="Caller Tenant")
    parser.add_argument(
        "--roles", type=_roles_arg, required=True, help="Comma-separated caller ACL roles"
    )


def resolve_vault(root: Path, command: str) -> Path | None:
    """Return the resolved Vault root, or explain on stderr why it cannot authorize reads."""
    resolved = root.resolve()
    if (resolved / "wiki").is_dir():
        return resolved
    print(f"{command}: no Vault at {resolved} (missing wiki/); pass --root <vault>", file=sys.stderr)
    return None


def read_through_egress(
    root: Path, graph_cmd: str, tenant: str, roles: set[str], **options: Any
) -> dict[str, Any]:
    """Run one graph read through the Egress Gate and return its result without the envelope."""
    from . import egress  # Egress imports this module, so import it on use.

    try:
        data = egress.egress_graph(root, graph_cmd, tenant, roles, **options)["data"]
    except egress.AccessDenied:
        # Same words as a Node that does not exist, so the caller learns nothing from a denial.
        raise _not_found(normalize_bundle_path(options["path"])) from None
    del data["redacted_by_rbac"]
    return data


def add_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--root", type=Path, default=v.DEFAULT_ROOT, help="Vault root, before or after the subcommand")
    sub = parser.add_subparsers(dest="query_command", required=True)

    p_exp = sub.add_parser("expand", help="Bounded multi-hop neighborhood traversal")
    p_exp.add_argument("path", help="Vault-relative path of the starting Node")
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
        # Suppressed, or it would overwrite a --root given before the subcommand.
        add_caller_arguments(p_sub, root_default=argparse.SUPPRESS)


def run(args: argparse.Namespace, parser: argparse.ArgumentParser | None = None) -> int:
    root = resolve_vault(args.root, "query")
    if root is None:
        return 2
    cmd = args.query_command
    if cmd == "expand":
        options = {"path": args.path, "edges": args.edges, "hops": args.hops, "limit": args.limit}
    elif cmd == "path":
        options = {
            "path": args.path_a,
            "path_b": args.path_b,
            "edges": args.edges,
            "hops": args.max_hops,
        }
    elif cmd == "as-of":
        options = {
            "path": args.path,
            "iso_date": args.date,
            "edges": args.edges,
            "hops": args.hops,
            "limit": args.limit,
        }
    elif cmd == "analytics":
        options = {"top": args.top}
    else:
        if parser is not None:
            parser.error(f"Unknown command: {cmd}")
        return 2

    try:
        result = read_through_egress(root, cmd, args.tenant, args.roles, **options)
    except (ValueError, LookupError) as exc:
        print(f"query: {exc}", file=sys.stderr)
        return 2
    except Neo4jError as exc:
        print_hint(neo4j_setup_hint(str(exc)))
        return 1
    except OSError as exc:  # Egress records each read in the Vault's metrics.jsonl.
        print(f"query: {exc}", file=sys.stderr)
        return 1

    if getattr(args, "json", False):
        print(json.dumps(result, indent=2))
    else:
        _print_text(cmd, result)
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Bounded Neo4j graph queries for engram."
    )
    add_arguments(parser)
    return run(parser.parse_args(argv), parser)


if __name__ == "__main__":
    raise SystemExit(main())
