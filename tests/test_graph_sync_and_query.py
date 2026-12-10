"""Unit tests for Neo4j graph sync idempotency, bi-temporal as-of queries, and graceful hints."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from engram import cli
from engram import graph_query as gq
from engram import sync_graph as sg
from engram.neo4j_client import Neo4jError


class FakeNeo4jClient:
    """In-memory mock Neo4j client verifying Cypher payloads without a live container."""

    def __init__(self) -> None:
        self.docs: dict[str, dict[str, Any]] = {}
        self.rels: list[dict[str, Any]] = []
        self.queries: list[tuple[str, dict[str, Any]]] = []

    def run_batch(
        self, statements: list[tuple[str, dict[str, Any] | None]]
    ) -> list[list[dict[str, Any]]]:
        return [self.query(stmt, params) for stmt, params in statements]

    def query(
        self, statement: str, params: dict[str, Any] | None = None
    ) -> list[dict[str, Any]]:
        p = params or {}
        self.queries.append((statement.strip(), p))

        if "RETURN d.path AS path, d.content_sha256 AS sha" in statement:
            return [
                {"path": path, "sha": doc["content_sha256"]}
                for path, doc in sorted(self.docs.items())
            ]
        if "MERGE (d:Document {path: doc.path})" in statement:
            for doc in p.get("docs", []):
                self.docs[doc["path"]] = dict(doc)
            return []
        if "DETACH DELETE s, d" in statement:
            for path in p.get("paths", []):
                self.docs.pop(path, None)
            return []
        if "CREATE (a)-[r:" in statement:
            rel_type = statement.split("CREATE (a)-[r:", 1)[1].split("]", 1)[0]
            for row in p.get("rows", []):
                self.rels.append({"type": rel_type, **row})
            return []
        if "RETURN docs, secs, srcs, count(r) AS rels" in statement:
            return [
                {
                    "docs": len(self.docs),
                    "secs": 0,
                    "srcs": 3,
                    "rels": len(self.rels),
                }
            ]
        if "MATCH (d:Document {path: $path})" in statement and "d.acl" in statement:
            target = p.get("path")
            doc = self.docs.get(target)
            if not doc:
                return []
            if p.get("tenant") is not None and doc.get("tenant") != p.get("tenant"):
                return []
            if p.get("roles") is not None and not (set(doc.get("acl", [])) & set(p["roles"])):
                return []
            return [doc]
        if "AS active" in statement:
            doc = self.docs.get(p.get("path"), {})
            as_of = p.get("as_of", "")
            vf = doc.get("valid_from")
            vt = doc.get("valid_to")
            active = (vf is None or vf <= as_of) and (vt is None or vt > as_of)
            return [{"active": active}]
        if "neighbor.valid_from AS valid_from" in statement:
            # Simulate Neo4j bi-temporal edge & node filtering
            as_of = p["as_of"]
            allowed_edges = set(p["edge_types"])
            anchor = p["path"]
            hits = []
            for rel in self.rels:
                if rel["type"] not in allowed_edges:
                    continue
                if rel["src"] != anchor and rel["dst"] != anchor:
                    continue
                rvf, rvt = rel.get("valid_from"), rel.get("valid_to")
                if not ((rvf is None or rvf <= as_of) and (rvt is None or rvt > as_of)):
                    continue
                nb_path = rel["dst"] if rel["src"] == anchor else rel["src"]
                nb = self.docs.get(nb_path, {"path": nb_path, "title": nb_path, "type": "Entity", "status": "stable"})
                nvf, nvt = nb.get("valid_from"), nb.get("valid_to")
                if not ((nvf is None or nvf <= as_of) and (nvt is None or nvt > as_of)):
                    continue
                hits.append(
                    {
                        "path": nb_path,
                        "label": "Document",
                        "title": nb.get("title", nb_path),
                        "type": nb.get("type", ""),
                        "status": nb.get("status", ""),
                        "valid_from": nvf,
                        "valid_to": nvt,
                        "hops": 1,
                        "chain": [
                            {
                                "type": rel["type"],
                                "from": rel["src"],
                                "to": rel["dst"],
                                "valid_from": rvf,
                                "valid_to": rvt,
                            }
                        ],
                    }
                )
            return hits
        if "ORDER BY d.path ASC" in statement:
            return list(self.docs.values())
        if "type(r) AS rel_type" in statement:
            return [
                {**r, "rel_type": r["type"]}
                for r in self.rels
                if r["src"] in self.docs and r["dst"] in self.docs
            ]
        return []


def test_graph_sync_idempotency(demo_vault_root: Path) -> None:
    client = FakeNeo4jClient()
    first = sg.sync(demo_vault_root, client, full=False)  # type: ignore[arg-type]
    assert first["synced_docs"] == 13
    assert first["unchanged_docs"] == 0
    assert first["deleted_docs"] == 0

    second = sg.sync(demo_vault_root, client, full=False)  # type: ignore[arg-type]
    assert second["synced_docs"] == 0
    assert second["unchanged_docs"] == 13
    assert second["deleted_docs"] == 0


def test_bitemporal_as_of_filtering(demo_vault_root: Path) -> None:
    client = FakeNeo4jClient()
    sg.sync(demo_vault_root, client, full=False)  # type: ignore[arg-type]

    # Before 2026-02-04: 0002-adaptive-sliding-window was not active yet
    res_jan = gq.run_as_of(
        client,  # type: ignore[arg-type]
        "/wiki/decisions/0001-adopt-token-bucket-limits.md",
        "2026-01-20",
        ["SUPERSEDES", "DEPENDS_ON"],
        hops=1,
        limit=10,
    )
    assert res_jan["anchor"]["active_as_of"] is True
    assert all(n["path"] != "/wiki/decisions/0002-adaptive-sliding-window.md" for n in res_jan["neighbors"])

    # On 2026-02-10: 0001 has expired (valid_to=2026-02-04), 0002 is active
    res_feb = gq.run_as_of(
        client,  # type: ignore[arg-type]
        "/wiki/decisions/0001-adopt-token-bucket-limits.md",
        "2026-02-10",
        ["SUPERSEDES", "DEPENDS_ON"],
        hops=1,
        limit=10,
    )
    assert res_feb["anchor"]["active_as_of"] is False


def test_analytics_and_bounds(demo_vault_root: Path) -> None:
    client = FakeNeo4jClient()
    sg.sync(demo_vault_root, client, full=False)  # type: ignore[arg-type]
    ana = gq.run_analytics(client, top=5)  # type: ignore[arg-type]
    assert ana["document_count"] == 13
    assert len(ana["top_hubs"]) == 5

    with pytest.raises(ValueError):
        gq.run_expand(client, "/wiki/entities/aurora-gateway.md", ["DEPENDS_ON"], hops=4, limit=10)  # type: ignore[arg-type]


def test_sync_and_query_graceful_hint_without_neo4j(
    demo_vault_root: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def _fail(*_args: Any, **_kwargs: Any) -> Any:
        raise Neo4jError("Connection refused")

    monkeypatch.setattr("engram.neo4j_client.Neo4jClient.query", _fail)
    monkeypatch.setattr("engram.neo4j_client.Neo4jClient.run_batch", _fail)

    rc_sync = cli.main(["sync-graph", "--root", str(demo_vault_root)])
    assert rc_sync == 1
    err_sync = capsys.readouterr().err
    assert "docker compose up -d" in err_sync

    rc_query = cli.main(["query", "analytics"])
    assert rc_query == 1
    err_query = capsys.readouterr().err
    assert "docker compose up -d" in err_query
