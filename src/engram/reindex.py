"""Cross-platform reindex runner for qmd hybrid search and Neo4j graph projection."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
from typing import Any

from . import sync_graph as sg
from . import validate as v
from .neo4j_client import Neo4jClient, Neo4jError
from .runtime import check_qmd, neo4j_setup_hint, print_hint, qmd_setup_hint


def _ensure_qmd_collection(qmd_bin: str, collection: str, path: Path) -> None:
    check = subprocess.run(
        [qmd_bin, "collection", "show", collection],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if check.returncode != 0:
        subprocess.run(
            [qmd_bin, "collection", "add", str(path), "--name", collection],
            check=True,
        )


def reindex_vault(
    root: Path,
    collection: str = "engram",
    skip_qmd: bool = False,
    skip_neo4j: bool = False,
    full_graph: bool = False,
) -> dict[str, Any]:
    resolved = root.resolve()
    result: dict[str, Any] = {
        "root": str(resolved),
        "qmd": {"status": "skipped"},
        "neo4j": {"status": "skipped"},
    }

    if not skip_qmd and os.environ.get("QMD_SKIP_REINDEX", "0") != "1":
        qmd_bin = check_qmd()
        if qmd_bin is None:
            raise FileNotFoundError(qmd_setup_hint())
        _ensure_qmd_collection(qmd_bin, collection, resolved)
        collections = [collection]
        tenants_dir = resolved / "wiki" / "tenants"
        if tenants_dir.is_dir():
            for tenant_dir in sorted(p for p in tenants_dir.iterdir() if p.is_dir()):
                t_col = f"{collection}-{tenant_dir.name}"
                _ensure_qmd_collection(qmd_bin, t_col, tenant_dir)
                collections.append(t_col)
        subprocess.run([qmd_bin, "update"], cwd=str(resolved.parent), check=True)
        for col in collections:
            subprocess.run([qmd_bin, "embed", "-c", col], cwd=str(resolved.parent), check=True)
        result["qmd"] = {"status": "ok", "collections": collections}

    if not skip_neo4j and os.environ.get("NEO4J_SKIP_SYNC", "0") != "1":
        client = Neo4jClient()
        stats = sg.sync(resolved, client, full=full_graph)
        result["neo4j"] = {"status": "ok", **stats}

    return result


def add_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--root", type=Path, default=v.DEFAULT_ROOT)
    parser.add_argument("--collection", default=os.environ.get("QMD_COLLECTION", "engram"))
    parser.add_argument("--skip-qmd", action="store_true", help="Skip qmd index update/embed")
    parser.add_argument("--skip-neo4j", action="store_true", help="Skip Neo4j graph projection sync")
    parser.add_argument("--full-graph", action="store_true", help="Full rebuild of Neo4j graph")
    parser.add_argument("--json", action="store_true")


def run(args: argparse.Namespace) -> int:
    root = args.root.resolve()
    if not root.is_dir():
        print(f"reindex: root not found: {root}", file=sys.stderr)
        return 2
    try:
        res = reindex_vault(
            root,
            collection=args.collection,
            skip_qmd=args.skip_qmd,
            skip_neo4j=args.skip_neo4j,
            full_graph=args.full_graph,
        )
    except FileNotFoundError as exc:
        print_hint(str(exc))
        return 1
    except Neo4jError as exc:
        print_hint(neo4j_setup_hint(str(exc)))
        return 1
    except subprocess.CalledProcessError as exc:
        print(f"reindex: external command failed ({exc.returncode}): {exc.cmd}", file=sys.stderr)
        return exc.returncode or 1

    if args.json:
        print(json.dumps(res, indent=2))
    else:
        print(f"reindex: qmd={res['qmd']['status']} neo4j={res['neo4j']['status']}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Refresh disposable qmd search index and Neo4j graph projection."
    )
    add_arguments(parser)
    return run(parser.parse_args(argv))


if __name__ == "__main__":
    raise SystemExit(main())
