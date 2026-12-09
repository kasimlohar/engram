"""Tier 3 tests: Neo4j sync idempotency, bi-temporal as-of, .claims/ spans, resolution."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from engram import graph_query as gq, resolve as res_mod, scaffold, sync_graph as sg, validate as v


class MockNeo4jClient:
    """In-memory mock Neo4j HTTP transactional client for deterministic CI tests."""

    def __init__(self) -> None:
        self.docs: dict[str, dict[str, Any]] = {}
        self.queries: list[tuple[str, dict[str, Any]]] = []

    def run_batch(self, statements: list[tuple[str, dict[str, Any] | None]]) -> list[list[dict[str, Any]]]:
        return [self.query(stmt, params) for stmt, params in statements]

    def query(self, statement: str, params: dict[str, Any] | None = None) -> list[dict[str, Any]]:
        params = params or {}
        self.queries.append((statement.strip(), params))
        if "RETURN d.path AS path, d.content_sha256 AS sha" in statement:
            return [{"path": p, "sha": d["content_sha256"]} for p, d in self.docs.items()]
        if "MERGE (d:Document {path: doc.path})" in statement:
            for doc in params.get("docs", []):
                self.docs[doc["path"]] = doc
            return []
        if "RETURN docs, secs, srcs, count(r) AS rels" in statement:
            return [{"docs": len(self.docs), "secs": 1, "srcs": 1, "rels": 2}]
        return []


def test_sync_graph_idempotency(tier1_vault: Path) -> None:
    scaffold.upgrade_vault(tier1_vault, to_tier=3)
    client = MockNeo4jClient()

    first = sg.sync(tier1_vault, client, full=False)  # type: ignore[arg-type]
    assert first["synced_docs"] >= 1
    assert first["unchanged_docs"] == 0

    second = sg.sync(tier1_vault, client, full=False)  # type: ignore[arg-type]
    assert second["synced_docs"] == 0
    assert second["unchanged_docs"] == first["synced_docs"]


def test_graph_query_bounds_and_as_of_validation() -> None:
    client = MockNeo4jClient()
    with pytest.raises(ValueError, match="--hops"):
        gq.run_expand(client, "/wiki/a.md", ["LINKS_TO"], hops=4, limit=10)  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="ISO-8601"):
        gq.run_as_of(client, "/wiki/a.md", "not-a-date", ["LINKS_TO"], hops=2, limit=10)  # type: ignore[arg-type]


def test_claims_span_invalidation_on_source_edit(tier1_vault: Path) -> None:
    scaffold.init_vault(tier1_vault.parent / "v3", tier=3)
    v3 = tier1_vault.parent / "v3"
    rep = v.Report()
    nodes = list(v.iter_nodes(v3))
    sc_cnt, cl_cnt, stale = v.validate_claims(v3, nodes, rep, tier=3)
    assert sc_cnt == 1 and cl_cnt == 1 and stale == 0 and not rep.errors

    # Mutate referenced line 3 in _sources/welcome.md -> claim becomes stale
    src = v3 / "_sources" / "welcome.md"
    lines = src.read_text(encoding="utf-8").splitlines()
    lines[2] = "Changed source sentence breaking provenance hash!"
    src.write_text("\n".join(lines) + "\n", encoding="utf-8")

    rep2 = v.Report()
    _, _, stale2 = v.validate_claims(v3, nodes, rep2, tier=3)
    assert stale2 == 1
    assert any("CLAIMS DISCIPLINE" in msg for _, msg in rep2.errors)


def test_entity_resolution_bands_and_merge(tier1_vault: Path) -> None:
    scaffold.upgrade_vault(tier1_vault, to_tier=3)
    src_sha = v.sha256_file(tier1_vault / "_sources" / "welcome.md")
    for slug in ("gateway-cache.md", "gateway-cache-copy.md"):
        (tier1_vault / "wiki" / "entities" / slug).write_text(
            "---\n"
            "type: Entity\n"
            'title: "Gateway Cache"\n'
            "status: draft\n"
            "generated:\n"
            "  by: process:test\n"
            '  at: "2026-12-01T00:00:00Z"\n'
            'stale_after: "2099-01-01"\n'
            "depends_on:\n"
            "  - /wiki/decisions/0001-initial-vault.md\n"
            "sources:\n"
            "  - id: welcome\n"
            "    resource: /_sources/welcome.md\n"
            f"    sha256: {src_sha}\n"
            "---\n\nShared neighborhood entity.[^welcome]\n",
            encoding="utf-8",
        )

    cands = res_mod.score_candidates(tier1_vault, use_neo4j=False)
    assert cands
    top = cands[0]
    assert top["band"] == "HIGH"
    assert top["action"] == "MERGE"

    res = res_mod.apply_merge(
        tier1_vault,
        "/wiki/entities/gateway-cache.md",
        "/wiki/entities/gateway-cache-copy.md",
    )
    assert res["canonical"] == "/wiki/entities/gateway-cache.md"
    assert not (tier1_vault / "wiki" / "entities" / "gateway-cache-copy.md").exists()
    assert (tier1_vault / "_archive" / "gateway-cache-copy.md").is_file()
