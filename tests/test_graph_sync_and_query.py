"""Unit tests for Neo4j graph sync idempotency, bi-temporal as-of queries, and graceful hints."""

from __future__ import annotations

from pathlib import Path
import re
from typing import Any

import pytest

from engram import cli
from engram import graph_query as gq
from engram import sync_graph as sg
from engram.neo4j_client import Neo4jError


DOC_COLUMNS = ("path", "title", "type", "status", "trust_tier", "tenant", "acl", "valid_from", "valid_to")


class FakeNeo4jClient:
    """In-memory mock Neo4j client verifying Cypher payloads without a live container.

    Like the real Projection, it answers from its own synced copy of each Node and never
    looks at the Markdown, so a Vault edited after ``sync`` leaves it stale.
    """

    def __init__(self) -> None:
        self.docs: dict[str, dict[str, Any]] = {}
        self.labels: dict[str, str] = {}
        self.rels: list[dict[str, Any]] = []
        self.queries: list[tuple[str, dict[str, Any]]] = []

    def run_batch(
        self, statements: list[tuple[str, dict[str, Any] | None]]
    ) -> list[list[dict[str, Any]]]:
        return [self.query(stmt, params) for stmt, params in statements]

    def _doc_allowed(self, path: str, p: dict[str, Any]) -> bool:
        """Apply $tenant and $roles to one Document, where null means no filter."""
        doc = self.docs.get(path)
        if doc is None:
            return False
        if p.get("tenant") is not None and doc.get("tenant") != p["tenant"]:
            return False
        return p.get("roles") is None or bool(set(doc.get("acl", [])) & set(p["roles"]))

    def _traverse(
        self, statement: str, p: dict[str, Any], start: str, as_of: str | None = None
    ) -> dict[str, tuple[list[str], list[dict[str, Any]]]]:
        """Shortest (nodes, chain) from start to every node the statement's guards let through."""
        bound = re.search(r"\*1\.\.(\d+)", statement)
        assert bound, "traversal must be bounded"
        guards_non_documents = "'engram-admin' IN $roles" in statement

        def active(item: dict[str, Any]) -> bool:
            vf, vt = item.get("valid_from"), item.get("valid_to")
            return as_of is None or ((vf is None or vf <= as_of) and (vt is None or vt > as_of))

        def node_ok(path: str) -> bool:
            if self.labels.get(path) == "Document":
                return self._doc_allowed(path, p) and active(self.docs[path])
            roles = p.get("roles")
            return not guards_non_documents or roles is None or "engram-admin" in roles

        if not node_ok(start):
            return {}
        reached: dict[str, tuple[list[str], list[dict[str, Any]]]] = {start: ([start], [])}
        frontier = [start]
        for _ in range(int(bound.group(1))):
            following: list[str] = []
            for cur in frontier:
                nodes, chain = reached[cur]
                for rel in self.rels:
                    if rel["type"] not in p["edge_types"] or cur not in (rel["src"], rel["dst"]):
                        continue
                    other = rel["dst"] if rel["src"] == cur else rel["src"]
                    if other in reached or not active(rel) or not node_ok(other):
                        continue
                    edge = {
                        "type": rel["type"],
                        "from": rel["src"],
                        "to": rel["dst"],
                        "valid_from": rel.get("valid_from"),
                        "valid_to": rel.get("valid_to"),
                    }
                    reached[other] = (nodes + [other], chain + [edge])
                    following.append(other)
            frontier = following
        return reached

    def _neighbors(
        self, statement: str, p: dict[str, Any], columns: tuple[str, ...], as_of: str | None = None
    ) -> list[dict[str, Any]]:
        hits = []
        for path, (_, chain) in self._traverse(statement, p, p["path"], as_of).items():
            if path == p["path"]:
                continue
            doc = self.docs.get(path, {})
            defaults = {"path": path, "title": path, "valid_from": None, "valid_to": None}
            hits.append(
                {
                    "path": path,
                    "label": self.labels[path],
                    **{col: doc.get(col, defaults.get(col, "")) for col in columns},
                    "hops": len(chain),
                    "chain": chain,
                }
            )
        hits.sort(key=lambda h: (h["hops"], h["path"]))
        return hits[: p["limit"]]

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
                self.labels[doc["path"]] = "Document"
            return []
        if "DETACH DELETE s, d" in statement:
            for path in p.get("paths", []):
                self.docs.pop(path, None)
                self.rels = [r for r in self.rels if path not in (r["src"], r["dst"])]
            return []
        if "MATCH (d)-[r]->()" in statement and "DELETE r" in statement:
            self.rels = [r for r in self.rels if r["src"] not in p["paths"]]
            return []
        created = re.search(
            r"MERGE \(\w+:(\w+) \{path: row\.dst\}\).*?(?:CREATE|MERGE) \(a\)-\[r:(\w+)",
            statement,
            re.DOTALL,
        )
        if created:
            label, rel_type = created.groups()
            for row in p.get("rows", []):
                self.labels.setdefault(row["dst"], label)
                self.rels.append({"type": rel_type, **row})
            return []
        if "RETURN docs, secs, srcs, count(r) AS rels" in statement:
            return [
                {
                    "docs": len(self.docs),
                    "secs": 0,
                    "srcs": sum(1 for label in self.labels.values() if label == "Source"),
                    "rels": len(self.rels),
                }
            ]
        if "MATCH (d:Document {path: $path})" in statement and "d.acl" in statement:
            if not self._doc_allowed(p["path"], p):
                return []
            return [{col: self.docs[p["path"]].get(col) for col in DOC_COLUMNS}]
        if "AS active" in statement:
            doc = self.docs.get(p.get("path"), {})
            as_of = p.get("as_of", "")
            vf = doc.get("valid_from")
            vt = doc.get("valid_to")
            active = (vf is None or vf <= as_of) and (vt is None or vt > as_of)
            return [{"active": active}]
        if "shortestPath(" in statement:
            if p["a"] == p["b"]:
                raise Neo4jError("The shortest path algorithm does not work when the start and end nodes are the same.")
            if p["a"] not in self.docs:
                return []
            hit = self._traverse(statement, p, p["a"]).get(p["b"])
            if hit is None:
                return []
            nodes, chain = hit
            return [
                {
                    "nodes": [
                        {
                            "path": n,
                            "title": self.docs.get(n, {}).get("title", n),
                            "label": self.labels[n],
                        }
                        for n in nodes
                    ],
                    "edges": chain,
                    "hops": len(chain),
                }
            ]
        if "neighbor.valid_from AS valid_from" in statement:
            columns = ("title", "type", "status", "valid_from", "valid_to")
            return self._neighbors(statement, p, columns, as_of=p["as_of"])
        if "AS chain" in statement:
            return self._neighbors(statement, p, ("title", "type", "status", "trust_tier", "tenant"))
        if "ORDER BY d.path ASC" in statement:
            columns = ("path", "title", "type", "status", "valid_from", "valid_to")
            return [
                {col: doc.get(col) for col in columns}
                for path, doc in sorted(self.docs.items())
                if self._doc_allowed(path, p)
            ]
        if "type(r) AS rel_type" in statement:
            return [
                {
                    "src": r["src"],
                    "dst": r["dst"],
                    "rel_type": r["type"],
                    "valid_from": r.get("valid_from"),
                    "valid_to": r.get("valid_to"),
                }
                for r in self.rels
                if self._doc_allowed(r["src"], p) and self._doc_allowed(r["dst"], p)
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

    rc_query = cli.main(
        ["query", "--root", str(demo_vault_root), "analytics"]
        + ["--tenant", "default", "--roles", "engram-reader"]
    )
    assert rc_query == 1
    err_query = capsys.readouterr().err
    assert "docker compose up -d" in err_query
