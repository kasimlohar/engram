#!/usr/bin/env python3
"""Code-enforced RBAC Egress Gate & Read-Time Nonce Delimiter Wrapper for engram.

Routes qmd search/query, Neo4j graph_query.py, and Markdown file reads through
deterministic tenant and ACL checks BEFORE any snippet or content is returned.
Never relies on prompt rules for confidentiality.
"""

from __future__ import annotations

import argparse
import json
import re
import secrets
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import graph_query as gq
from metrics import log_metric
from neo4j_client import Neo4jClient, Neo4jError
import validate as v


def _authorize_doc(
    root: Path,
    bundle_path: str,
    caller_tenant: str,
    caller_roles: set[str],
) -> tuple[bool, dict[str, Any]]:
    """Fail-closed RBAC check against Markdown YAML frontmatter on disk."""
    norm = bundle_path if bundle_path.startswith("/") else "/" + bundle_path
    resolved, err = v.resolve_bundle_path(root, norm)
    if err is not None or resolved is None or not resolved.is_file():
        return False, {"reason": "missing_file"}

    rel = v.relpath(resolved, root)
    if not (rel.startswith("wiki/") or rel.startswith("research/")):
        # Raw _sources/, _quarantine/, and root docs are never exposed to non-admin egress.
        if "engram-admin" in caller_roles and caller_tenant == "default":
            return True, {
                "path": f"/{rel}",
                "tenant": "default",
                "trust_tier": "trusted",
                "acl": ["engram-admin"],
                "title": resolved.stem,
                "abs_path": resolved,
            }
        return False, {"reason": "non_node_restricted"}

    fm = v.read_frontmatter(resolved)
    if fm is None:
        return False, {"reason": "missing_frontmatter"}
    doc_tenant = str(fm.get("tenant") or "").strip()
    raw_acl = fm.get("acl")
    if isinstance(raw_acl, list):
        doc_acl = {str(r).strip() for r in raw_acl if isinstance(r, str) and r.strip()}
    elif isinstance(raw_acl, str) and raw_acl.strip():
        doc_acl = {raw_acl.strip()}
    else:
        doc_acl = set()

    if not doc_tenant or doc_tenant != caller_tenant:
        return False, {"reason": "tenant_mismatch"}
    if not (caller_roles & doc_acl):
        return False, {"reason": "acl_denied"}

    return True, {
        "path": f"/{rel}",
        "tenant": doc_tenant,
        "acl": sorted(doc_acl),
        "trust_tier": str(fm.get("trust_tier") or "untrusted"),
        "title": str(fm.get("title") or resolved.stem),
        "abs_path": resolved,
    }


def _wrap_read_nonce(content: str, path: str, trust_tier: str, tenant: str) -> tuple[str, str]:
    nonce = secrets.token_hex(16)
    wrapped = (
        f"<<<RECALLED_MEMORY_NONCE_{nonce} path={path} "
        f"trust_tier={trust_tier} tenant={tenant}>>>\n"
        f"{content.rstrip()}\n"
        f"<<<END_RECALLED_MEMORY_NONCE_{nonce} path={path}>>>"
    )
    return nonce, wrapped


def _estimate_tokens(text: str) -> int:
    return max(1, (len(text) + 3) // 4) if text else 0


def _resolve_qmd_collection(tenant: str) -> str:
    tenant_collection = f"engram-{tenant}"
    qmd_bin = shutil.which("qmd")
    if qmd_bin is None:
        return "engram"
    try:
        res = subprocess.run(
            [qmd_bin, "collection", "show", tenant_collection],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=5,
        )
        if res.returncode == 0:
            return tenant_collection
    except Exception:
        pass
    return "engram"


def _qmd_file_to_bundle(file_ref: str, collection: str) -> str:
    prefix = f"qmd://{collection}/"
    if file_ref.startswith(prefix):
        return "/" + file_ref[len(prefix) :].lstrip("/")
    match = re.match(r"^qmd://[^/]+/(.+)$", file_ref)
    if match:
        return "/" + match.group(1).lstrip("/")
    return file_ref if file_ref.startswith("/") else "/" + file_ref


def egress_read(
    root: Path,
    path: str,
    tenant: str,
    roles: set[str],
    cost_usd: float = 0.0,
) -> tuple[bool, dict[str, Any]]:
    t0 = time.perf_counter()
    allowed, meta = _authorize_doc(root, path, tenant, roles)
    latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    if not allowed:
        log_metric(
            root,
            "query_cost_and_latency",
            mode="read",
            tenant=tenant,
            latency_ms=latency_ms,
            tokens=0,
            cost_usd=cost_usd,
            returned_count=0,
            redacted_rbac_count=1,
        )
        return False, {"error": f"ACCESS DENIED ({meta.get('reason')})", "path": path}

    raw = meta["abs_path"].read_text(encoding="utf-8-sig")
    nonce, wrapped = _wrap_read_nonce(raw, meta["path"], meta["trust_tier"], meta["tenant"])
    tokens = _estimate_tokens(wrapped)
    log_metric(
        root,
        "query_cost_and_latency",
        mode="read",
        tenant=tenant,
        latency_ms=latency_ms,
        tokens=tokens,
        cost_usd=cost_usd,
        returned_count=1,
        redacted_rbac_count=0,
    )
    return True, {
        "path": meta["path"],
        "tenant": meta["tenant"],
        "trust_tier": meta["trust_tier"],
        "nonce": nonce,
        "wrapped": wrapped,
    }


def _fallback_grep_hits(root: Path, query: str, limit: int) -> list[dict[str, Any]]:
    terms = [t.casefold() for t in re.findall(r"[A-Za-z0-9_.-]+", query) if len(t) >= 2]
    hits: list[dict[str, Any]] = []
    for doc in v.iter_nodes(root):
        text = doc.read_text(encoding="utf-8-sig")
        lowered = text.casefold()
        score = sum(lowered.count(term) for term in terms)
        if score <= 0:
            continue
        lines = text.splitlines()
        snippet = "\n".join(lines[:6])
        for idx, line in enumerate(lines):
            if any(term in line.casefold() for term in terms):
                lo = max(0, idx - 1)
                hi = min(len(lines), idx + 4)
                snippet = "\n".join(lines[lo:hi])
                break
        hits.append(
            {
                "file": "/" + v.relpath(doc, root),
                "score": float(score),
                "snippet": snippet,
            }
        )
    hits.sort(key=lambda h: (-h["score"], h["file"]))
    return hits[:limit]


def egress_search(
    root: Path,
    query: str,
    tenant: str,
    roles: set[str],
    mode: str = "bm25",
    limit: int = 5,
    cost_usd: float = 0.0,
) -> dict[str, Any]:
    t0 = time.perf_counter()
    collection = _resolve_qmd_collection(tenant)
    fetch_k = min(50, max(limit * 4, 15))
    raw_hits: list[dict[str, Any]] = []

    qmd_bin = shutil.which("qmd")
    if qmd_bin is not None:
        if mode == "hybrid":
            cmd = [qmd_bin, "query", f"lex: {query}\nvec: {query}", "-c", collection, "--no-rerank", "--format", "json", "-n", str(fetch_k)]
        else:
            cmd = [qmd_bin, "search", query, "-c", collection, "--format", "json", "-n", str(fetch_k)]
        res = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
        if res.returncode == 0 and res.stdout.strip():
            try:
                parsed = json.loads(res.stdout)
                if isinstance(parsed, list):
                    raw_hits = parsed
            except json.JSONDecodeError:
                raw_hits = []

    if not raw_hits:
        raw_hits = _fallback_grep_hits(root, query, fetch_k)

    allowed_hits: list[dict[str, Any]] = []
    redacted_count = 0
    for hit in raw_hits:
        file_ref = str(hit.get("file", ""))
        bundle_path = _qmd_file_to_bundle(file_ref, collection)
        ok, meta = _authorize_doc(root, bundle_path, tenant, roles)
        if not ok:
            redacted_count += 1
            continue
        snippet = str(hit.get("snippet") or "")
        nonce, wrapped = _wrap_read_nonce(snippet, meta["path"], meta["trust_tier"], meta["tenant"])
        allowed_hits.append(
            {
                "path": meta["path"],
                "title": meta["title"],
                "trust_tier": meta["trust_tier"],
                "tenant": meta["tenant"],
                "score": hit.get("score"),
                "nonce": nonce,
                "wrapped_snippet": wrapped,
            }
        )
        if len(allowed_hits) >= limit:
            break

    latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    total_tokens = sum(_estimate_tokens(item["wrapped_snippet"]) for item in allowed_hits)
    log_metric(
        root,
        "query_cost_and_latency",
        mode=f"search:{mode}",
        tenant=tenant,
        collection=collection,
        latency_ms=latency_ms,
        tokens=total_tokens,
        cost_usd=cost_usd,
        returned_count=len(allowed_hits),
        redacted_rbac_count=redacted_count,
    )
    return {
        "query": query,
        "mode": mode,
        "collection": collection,
        "tenant": tenant,
        "returned": len(allowed_hits),
        "redacted_by_rbac": redacted_count,
        "hits": allowed_hits,
    }


def egress_graph(
    root: Path,
    graph_cmd: str,
    tenant: str,
    roles: set[str],
    path: str | None = None,
    path_b: str | None = None,
    edges: str = "",
    hops: int = 2,
    limit: int = 25,
    iso_date: str | None = None,
    top: int = 10,
    cost_usd: float = 0.0,
) -> dict[str, Any]:
    t0 = time.perf_counter()
    client = Neo4jClient()
    role_list = sorted(roles)
    edge_types = gq.parse_edge_filter(edges)

    if graph_cmd == "expand":
        if not path:
            raise ValueError("expand requires --path")
        ok, meta = _authorize_doc(root, path, tenant, roles)
        if not ok:
            raise PermissionError(f"ACCESS DENIED to anchor {path} ({meta.get('reason')})")
        raw = gq.run_expand(client, path, edge_types, hops, limit, tenant=tenant, roles=role_list)
        filtered = []
        redacted = 0
        for nb in raw["neighbors"]:
            if nb["label"] == "Document":
                n_ok, _ = _authorize_doc(root, nb["path"], tenant, roles)
                if not n_ok:
                    redacted += 1
                    continue
            elif "engram-admin" not in roles:
                redacted += 1
                continue
            filtered.append(nb)
        raw["neighbors"] = filtered
        raw["count"] = len(filtered)
        raw["redacted_by_rbac"] = redacted
    elif graph_cmd == "path":
        if not path or not path_b:
            raise ValueError("path requires --path and --path-b")
        raw = gq.run_path(client, path, path_b, edge_types, hops, tenant=tenant, roles=role_list)
        raw["redacted_by_rbac"] = 0
    elif graph_cmd == "as-of":
        if not path or not iso_date:
            raise ValueError("as-of requires --path and --date")
        ok, meta = _authorize_doc(root, path, tenant, roles)
        if not ok:
            raise PermissionError(f"ACCESS DENIED to anchor {path} ({meta.get('reason')})")
        raw = gq.run_as_of(client, path, iso_date, edge_types, hops, limit, tenant=tenant, roles=role_list)
        filtered = [
            nb for nb in raw["neighbors"]
            if (nb["label"] == "Document" and _authorize_doc(root, nb["path"], tenant, roles)[0])
            or (nb["label"] != "Document" and "engram-admin" in roles)
        ]
        raw["redacted_by_rbac"] = len(raw["neighbors"]) - len(filtered)
        raw["neighbors"] = filtered
        raw["count"] = len(filtered)
    elif graph_cmd == "analytics":
        raw = gq.run_analytics(client, top=top, tenant=tenant, roles=role_list)
        raw["redacted_by_rbac"] = 0
    else:
        raise ValueError(f"Unsupported graph subcommand: {graph_cmd}")

    latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    payload_text = json.dumps(raw, indent=2)
    nonce, wrapped = _wrap_read_nonce(payload_text, f"/graph/{graph_cmd}", "derived", tenant)
    log_metric(
        root,
        "query_cost_and_latency",
        mode=f"graph:{graph_cmd}",
        tenant=tenant,
        latency_ms=latency_ms,
        tokens=_estimate_tokens(wrapped),
        cost_usd=cost_usd,
        returned_count=raw.get("count", len(raw.get("top_hubs", []))),
        redacted_rbac_count=raw.get("redacted_by_rbac", 0),
    )
    return {"tenant": tenant, "roles": role_list, "nonce": nonce, "data": raw, "wrapped": wrapped}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Code-enforced RBAC Egress Gate for engram."
    )
    parser.add_argument("--root", type=Path, default=v.DEFAULT_ROOT)
    sub = parser.add_subparsers(dest="command", required=True)

    p_read = sub.add_parser("read", help="RBAC-checked file read wrapped in nonce delimiters")
    p_read.add_argument("path")
    p_read.add_argument("--tenant", required=True)
    p_read.add_argument("--roles", required=True, help="Comma-separated caller roles")
    p_read.add_argument("--cost-usd", type=float, default=0.0)
    p_read.add_argument("--json", action="store_true")

    p_search = sub.add_parser("search", help="RBAC-filtered qmd search/query wrapped in nonce delimiters")
    p_search.add_argument("query")
    p_search.add_argument("--tenant", required=True)
    p_search.add_argument("--roles", required=True, help="Comma-separated caller roles")
    p_search.add_argument("--mode", choices=["bm25", "hybrid"], default="bm25")
    p_search.add_argument("--limit", type=int, default=5)
    p_search.add_argument("--cost-usd", type=float, default=0.0)
    p_search.add_argument("--json", action="store_true")

    p_graph = sub.add_parser("graph", help="RBAC-filtered Neo4j graph_query wrapper")
    p_graph.add_argument("graph_cmd", choices=["expand", "path", "as-of", "analytics"])
    p_graph.add_argument("--path")
    p_graph.add_argument("--path-b")
    p_graph.add_argument("--edges", default="")
    p_graph.add_argument("--hops", type=int, default=2)
    p_graph.add_argument("--limit", type=int, default=25)
    p_graph.add_argument("--date")
    p_graph.add_argument("--top", type=int, default=10)
    p_graph.add_argument("--tenant", required=True)
    p_graph.add_argument("--roles", required=True, help="Comma-separated caller roles")
    p_graph.add_argument("--cost-usd", type=float, default=0.0)
    p_graph.add_argument("--json", action="store_true")

    args = parser.parse_args(argv)
    root = args.root.resolve()
    roles = {r.strip() for r in args.roles.split(",") if r.strip()}
    if not roles:
        print("egress: --roles must include at least one role", file=sys.stderr)
        return 2

    try:
        if args.command == "read":
            ok, payload = egress_read(root, args.path, args.tenant, roles, cost_usd=args.cost_usd)
            if args.json:
                print(json.dumps(payload, indent=2))
            else:
                print(payload["wrapped"] if ok else payload["error"])
            return 0 if ok else 1

        if args.command == "search":
            res = egress_search(
                root,
                args.query,
                args.tenant,
                roles,
                mode=args.mode,
                limit=args.limit,
                cost_usd=args.cost_usd,
            )
            if args.json:
                print(json.dumps(res, indent=2))
            else:
                print(
                    f"egress search ({res['mode']}, tenant={res['tenant']}): "
                    f"{res['returned']} hit(s), {res['redacted_by_rbac']} redacted by RBAC"
                )
                for hit in res["hits"]:
                    print(hit["wrapped_snippet"])
            return 0

        if args.command == "graph":
            res = egress_graph(
                root,
                args.graph_cmd,
                args.tenant,
                roles,
                path=args.path,
                path_b=args.path_b,
                edges=args.edges,
                hops=args.hops,
                limit=args.limit,
                iso_date=args.date,
                top=args.top,
                cost_usd=args.cost_usd,
            )
            if args.json:
                print(json.dumps(res, indent=2))
            else:
                print(res["wrapped"])
            return 0
    except PermissionError as exc:
        print(f"egress: {exc}", file=sys.stderr)
        return 1
    except (ValueError, LookupError, Neo4jError) as exc:
        print(f"egress: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
