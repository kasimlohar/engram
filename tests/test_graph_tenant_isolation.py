"""Tenant isolation on every graph read: `egress graph`, `query`, and the MCP server.

The Vault's Markdown decides who may see a Node. These tests read through the public entry
points, on a Projection that is either in step with the Vault or stale.
"""

from __future__ import annotations

import io
import json
from pathlib import Path
from typing import Any

import pytest

from engram import cli
from engram import egress as eg
from engram import graph_mcp
from engram import sync_graph as sg
from test_graph_sync_and_query import FakeNeo4jClient

SECRET = "/wiki/entities/partner-settlement-keys.md"
RUNBOOK = "/wiki/entities/payout-runbook.md"
POLICY = "/wiki/entities/tenant-rbac-policy.md"
GATEWAY = "/wiki/entities/aurora-gateway.md"
LEDGER = "/wiki/entities/ledger-service.md"
CACHING = "/wiki/concepts/cache-invalidation-strategy.md"
TOKEN_BUCKET = "/wiki/concepts/token-bucket-rate-limiting.md"
ADOPT_LIMITS = "/wiki/decisions/0001-adopt-token-bucket-limits.md"
RFC = "/_sources/2026-01-10-aurora-architecture-rfc.md"
MISSING = "/wiki/entities/no-such-node.md"

READER = {"tenant": "default", "roles": {"engram-reader"}}
ADMIN = {"tenant": "default", "roles": {"engram-admin"}}
PARTNER = {"tenant": "partner-alpha", "roles": {"sec-ops"}}
READER_FLAGS = ["--tenant", "default", "--roles", "engram-reader"]
PARTNER_FLAGS = ["--tenant", "partner-alpha", "--roles", "sec-ops"]


@pytest.fixture()
def vault(vault_copy: Path) -> Path:
    """Demo vault plus a default-tenant Node whose only DEPENDS_ON route runs through SECRET."""
    (vault_copy / RUNBOOK.lstrip("/")).write_text(
        "---\n"
        "type: Entity\n"
        'title: "Payout runbook"\n'
        "status: stable\n"
        "trust_tier: trusted\n"
        "tenant: default\n"
        "acl:\n"
        "  - engram-reader\n"
        "  - engram-admin\n"
        "depends_on:\n"
        f"  - {SECRET}\n"
        "---\n\n# Payout runbook\n",
        encoding="utf-8",
    )
    return vault_copy


def _project(vault: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    fake = FakeNeo4jClient()
    sg.sync(vault, fake)  # type: ignore[arg-type]
    monkeypatch.setattr(
        "engram.neo4j_client.Neo4jClient.query",
        lambda _self, statement, params=None: fake.query(statement, params),
    )


@pytest.fixture()
def fresh(vault: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A Projection in step with the Vault."""
    _project(vault, monkeypatch)
    return vault


@pytest.fixture()
def stale(vault: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """SECRET was a default-tenant Node at the last sync and has moved to partner-alpha since."""
    node = vault / SECRET.lstrip("/")
    current = node.read_text(encoding="utf-8")
    before = current.replace("tenant: partner-alpha", "tenant: default").replace(
        "  - sec-ops\n", "  - engram-reader\n"
    )
    assert before != current
    node.write_text(before, encoding="utf-8")
    _project(vault, monkeypatch)
    node.write_text(current, encoding="utf-8")
    return vault


def _assert_secret_absent(output: Any) -> None:
    text = output if isinstance(output, str) else json.dumps(output)
    assert "partner-settlement-keys" not in text
    assert "Partner settlement keys" not in text


def _paths(neighbors: list[dict[str, Any]]) -> set[str]:
    return {nb["path"] for nb in neighbors}


# --- Egress: a stale Projection never outranks the Markdown on disk ---------------------


def test_egress_expand_hides_neighbors_reached_through_a_denied_node(stale: Path) -> None:
    data = eg.egress_graph(stale, "expand", **READER, path=RUNBOOK, edges="DEPENDS_ON")["data"]
    _assert_secret_absent(data)
    assert data["neighbors"] == []
    assert data["count"] == 0


def test_egress_as_of_hides_neighbors_reached_through_a_denied_node(stale: Path) -> None:
    data = eg.egress_graph(
        stale, "as-of", **READER, path=RUNBOOK, edges="DEPENDS_ON", iso_date="2026-04-01"
    )["data"]
    _assert_secret_absent(data)
    assert data["neighbors"] == []
    assert data["count"] == 0


def test_egress_path_through_a_denied_node_is_not_found(stale: Path) -> None:
    data = eg.egress_graph(
        stale, "path", **READER, path=RUNBOOK, path_b=POLICY, edges="DEPENDS_ON", hops=5
    )["data"]
    _assert_secret_absent(data)
    assert data["found"] is False
    assert data["hops"] is None
    assert data["nodes"] == []
    assert data["edges"] == []


@pytest.mark.parametrize("graph", ["fresh", "stale"])
@pytest.mark.parametrize("denied_end", ["path", "path_b"])
def test_egress_path_to_a_denied_node_looks_like_a_missing_node(
    graph: str, denied_end: str, request: pytest.FixtureRequest
) -> None:
    root = request.getfixturevalue(graph)

    def read(target: str) -> dict[str, Any]:
        ends = {"path": POLICY, "path_b": POLICY, denied_end: target}
        res = eg.egress_graph(root, "path", **READER, **ends, hops=5, high_stakes=True)
        del res["nonce"], res["wrapped"]
        res.get("consensus", {}).pop("consensus_latency_ms", None)
        return json.loads(json.dumps(res).replace(target, "<target>"))

    denied = read(SECRET)
    assert denied["data"]["found"] is False
    assert denied == read(MISSING)


@pytest.mark.parametrize("graph", ["fresh", "stale"])
def test_query_path_from_a_node_to_itself_has_no_hops(
    graph: str,
    request: pytest.FixtureRequest,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.chdir(request.getfixturevalue(graph))

    def read(node: str) -> dict[str, Any]:
        # The second spelling has no leading slash and names the same Node.
        argv = ["query", "path", node, node.lstrip("/"), *READER_FLAGS, "--json"]
        assert cli.main(argv) == 0
        return json.loads(capsys.readouterr().out)

    same = read(POLICY)
    assert (same["found"], same["hops"], same["edges"]) == (True, 0, [])
    assert same["nodes"] == [{"path": POLICY, "title": "Tenant RBAC policy", "label": "Document"}]

    denied = read(SECRET)
    assert denied["found"] is False
    assert json.loads(json.dumps(denied).replace(SECRET, MISSING)) == read(MISSING)


def test_egress_analytics_ignores_denied_nodes(
    stale: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from_stale = eg.egress_graph(stale, "analytics", **READER, top=50)["data"]
    _assert_secret_absent(from_stale)
    # 13 demo Nodes, less SECRET, plus RUNBOOK. Nothing else links to RUNBOOK, so it stands alone.
    assert from_stale["document_count"] == 13
    assert {"size": 1, "members": [RUNBOOK]} in from_stale["clusters"]

    _project(stale, monkeypatch)
    assert from_stale == eg.egress_graph(stale, "analytics", **READER, top=50)["data"]


# --- Egress: only engram-admin sees Source and Resource nodes ---------------------------


def test_egress_path_hides_sources_from_non_admins(fresh: Path) -> None:
    def read(caller: dict[str, Any], path_b: str) -> dict[str, Any]:
        return eg.egress_graph(
            fresh, "path", **caller, path=GATEWAY, path_b=path_b, edges="CITES", hops=5
        )["data"]

    for target in (RFC, CACHING):
        denied = read(READER, target)
        assert denied["found"] is False
        assert denied["nodes"] == [] and denied["edges"] == []

    assert [n["path"] for n in read(ADMIN, CACHING)["nodes"]] == [GATEWAY, RFC, CACHING]
    assert [n["path"] for n in read(ADMIN, RFC)["nodes"]] == [GATEWAY, RFC]


@pytest.mark.parametrize("graph_cmd", ["expand", "as-of"])
def test_egress_neighbor_chains_hide_sources_from_non_admins(fresh: Path, graph_cmd: str) -> None:
    def read(caller: dict[str, Any]) -> dict[str, Any]:
        return eg.egress_graph(
            fresh, graph_cmd, **caller, path=GATEWAY, edges="CITES", iso_date="2026-04-01"
        )["data"]

    reader = read(READER)
    assert "_sources" not in json.dumps(reader)
    assert reader["neighbors"] == []
    assert {RFC, CACHING} <= _paths(read(ADMIN)["neighbors"])


def test_egress_path_finds_the_authorized_route_past_a_shorter_one_through_a_source(
    fresh: Path,
) -> None:
    data = eg.egress_graph(
        fresh,
        "path",
        **READER,
        path=CACHING,
        path_b=TOKEN_BUCKET,
        edges="CITES,DEPENDS_ON,RELATED",
        hops=5,
    )["data"]
    assert data["found"] is True
    assert data["hops"] == 3
    assert [n["path"] for n in data["nodes"]][1:-1] in (
        [GATEWAY, ADOPT_LIMITS],
        [GATEWAY, "/wiki/decisions/0002-adaptive-sliding-window.md"],
    )


def test_egress_checks_a_node_that_the_projection_labels_as_a_source(
    vault: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # A Source Reference is projected as written, so this one puts SECRET behind a Source label.
    alias = f"/_sources/..{SECRET}"
    runbook = vault / RUNBOOK.lstrip("/")
    text = runbook.read_text(encoding="utf-8")
    runbook.write_text(
        text.replace("depends_on:", f"sources:\n  - id: alias\n    resource: {alias}\ndepends_on:")
        + "\nPaid out weekly.[^alias]\n",
        encoding="utf-8",
    )
    _project(vault, monkeypatch)
    data = eg.egress_graph(vault, "expand", **ADMIN, path=RUNBOOK, edges="CITES")["data"]
    _assert_secret_absent(data)
    assert data["neighbors"] == []


# --- engram mcp -------------------------------------------------------------------------


def _call_mcp(
    start: Any,
    calls: list[tuple[str, dict[str, Any]]],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> list[dict[str, Any]]:
    requests = [
        {"jsonrpc": "2.0", "id": i, "method": "tools/call", "params": {"name": n, "arguments": a}}
        for i, (n, a) in enumerate(calls)
    ]
    monkeypatch.setattr("sys.stdin", io.StringIO("\n".join(map(json.dumps, requests)) + "\n"))
    assert start() == 0
    return [json.loads(line) for line in capsys.readouterr().out.splitlines()]


def _payload(response: dict[str, Any]) -> dict[str, Any]:
    return json.loads(response["result"]["content"][0]["text"])


# Each call reaches SECRET unless the server applies the caller's Tenant and roles.
MCP_CALLS: list[tuple[str, dict[str, Any]]] = [
    ("graph_expand", {"path": POLICY}),
    ("graph_path", {"path_a": RUNBOOK, "path_b": POLICY, "edges": "DEPENDS_ON"}),
    ("graph_as_of", {"path": POLICY, "date": "2026-04-01"}),
    ("graph_analytics", {"top": 50}),
]


@pytest.mark.parametrize("graph", ["fresh", "stale"])
@pytest.mark.parametrize("call", MCP_CALLS, ids=[name for name, _ in MCP_CALLS])
def test_mcp_never_returns_another_tenants_node(
    graph: str,
    call: tuple[str, dict[str, Any]],
    request: pytest.FixtureRequest,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.chdir(request.getfixturevalue(graph))
    name, args = call
    # A model that names another Tenant in its arguments gains nothing by it.
    forged = {**args, "tenant": "partner-alpha", "roles": "sec-ops"}
    responses = _call_mcp(
        lambda: graph_mcp.main(READER_FLAGS), [(name, args), (name, forged)], monkeypatch, capsys
    )
    honest = _payload(responses[0])
    _assert_secret_absent(honest)
    assert _payload(responses[1]) == honest
    if name == "graph_path":
        assert honest["found"] is False
    elif name == "graph_analytics":
        assert honest["document_count"] == 13
    else:
        assert GATEWAY in _paths(honest["neighbors"])


def test_mcp_serves_the_tenant_it_was_started_for(
    fresh: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    (response,) = _call_mcp(
        lambda: cli.main(["mcp", "--root", str(fresh), *PARTNER_FLAGS]),
        [("graph_analytics", {})],
        monkeypatch,
        capsys,
    )
    assert _payload(response)["clusters"] == [{"size": 1, "members": [SECRET]}]


@pytest.mark.parametrize("graph", ["fresh", "stale"])
def test_mcp_denied_anchor_looks_like_a_missing_one(
    graph: str,
    request: pytest.FixtureRequest,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.chdir(request.getfixturevalue(graph))
    denied, missing = _call_mcp(
        lambda: graph_mcp.main(READER_FLAGS),
        [("graph_expand", {"path": SECRET}), ("graph_expand", {"path": MISSING})],
        monkeypatch,
        capsys,
    )
    assert denied["error"]["message"].replace(SECRET, MISSING) == missing["error"]["message"]


def test_mcp_tools_do_not_offer_tenant_or_roles() -> None:
    for tool in graph_mcp.TOOLS:
        assert not {"tenant", "roles"} & set(tool["inputSchema"]["properties"]), tool["name"]


BAD_CALLER_FLAGS = [
    ([], "--tenant"),
    (["--tenant", "default"], "--roles"),
    (["--roles", "engram-reader"], "--tenant"),
    (["--tenant", " ", "--roles", "engram-reader"], "--tenant"),
    (["--tenant", "default", "--roles", " , "], "--roles"),
]


@pytest.mark.parametrize(("flags", "named"), BAD_CALLER_FLAGS)
def test_mcp_refuses_to_start_without_tenant_and_roles(
    flags: list[str],
    named: str,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr("sys.stdin", io.StringIO(""))
    with pytest.raises(SystemExit) as exc:
        cli.main(["mcp", *flags])
    assert exc.value.code == 2
    assert named in capsys.readouterr().err.splitlines()[-1]


# --- engram query -----------------------------------------------------------------------

QUERIES = {
    "expand": ["expand", POLICY],
    "path": ["path", RUNBOOK, POLICY, "--edges", "DEPENDS_ON"],
    "as-of": ["as-of", POLICY, "--date", "2026-04-01"],
    "analytics": ["analytics", "--top", "50"],
}


@pytest.mark.parametrize("command", QUERIES)
@pytest.mark.parametrize(("flags", "named"), BAD_CALLER_FLAGS)
def test_query_requires_tenant_and_roles(
    fresh: Path,
    command: str,
    flags: list[str],
    named: str,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.chdir(fresh)
    with pytest.raises(SystemExit) as exc:
        cli.main(["query", *QUERIES[command], *flags])
    assert exc.value.code == 2
    captured = capsys.readouterr()
    assert captured.out == ""
    assert named in captured.err.splitlines()[-1]


@pytest.mark.parametrize("graph", ["fresh", "stale"])
@pytest.mark.parametrize("as_json", [True, False], ids=["json", "text"])
@pytest.mark.parametrize("command", QUERIES)
def test_query_never_prints_another_tenants_node(
    graph: str,
    as_json: bool,
    command: str,
    request: pytest.FixtureRequest,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.chdir(request.getfixturevalue(graph))
    argv = ["query", *QUERIES[command], *READER_FLAGS] + (["--json"] if as_json else [])
    assert cli.main(argv) == 0
    out = capsys.readouterr().out
    _assert_secret_absent(out)
    assert POLICY in out


@pytest.mark.parametrize("graph", ["fresh", "stale"])
@pytest.mark.parametrize("target", [SECRET, MISSING])
def test_query_gives_denied_and_missing_anchors_the_same_error(
    graph: str,
    target: str,
    request: pytest.FixtureRequest,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.chdir(request.getfixturevalue(graph))
    assert cli.main(["query", "expand", target, *READER_FLAGS]) == 2
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err == f"query: Document not found or access denied in Neo4j: {target}\n"


@pytest.mark.parametrize("before_subcommand", [True, False])
def test_query_reads_the_vault_named_by_root(
    fresh: Path, before_subcommand: bool, capsys: pytest.CaptureFixture[str]
) -> None:
    root = ["--root", str(fresh)]
    argv = ["analytics", *PARTNER_FLAGS, "--json"]
    argv = [*root, *argv] if before_subcommand else [*argv, *root]
    assert cli.main(["query", *argv]) == 0
    assert json.loads(capsys.readouterr().out)["clusters"] == [{"size": 1, "members": [SECRET]}]


@pytest.mark.parametrize("command", [["query", "analytics"], ["mcp"]], ids=["query", "mcp"])
def test_graph_reads_refuse_a_root_that_is_not_a_vault(
    command: list[str],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr("sys.stdin", io.StringIO(""))
    assert cli.main([*command, "--root", str(tmp_path), *READER_FLAGS]) == 2
    assert "--root" in capsys.readouterr().err
    assert list(tmp_path.iterdir()) == []


def test_graph_reads_report_a_vault_they_cannot_log_to(
    fresh: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    (fresh / "metrics.jsonl").unlink(missing_ok=True)
    (fresh / "metrics.jsonl").mkdir()
    flags = ["--root", str(fresh), *READER_FLAGS]
    assert cli.main(["query", "analytics", *flags]) == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err.startswith("query: ")

    (response,) = _call_mcp(
        lambda: cli.main(["mcp", *flags]), [("graph_analytics", {})], monkeypatch, capsys
    )
    assert "error" in response


# The next two pass before and after the fix: they pin the output that `query` already had.

EDGE = {"type": "DEPENDS_ON", "from": GATEWAY, "to": LEDGER, "valid_from": None, "valid_to": None}


def test_query_json_output_is_unchanged(
    fresh: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.chdir(fresh)

    def read(*argv: str) -> dict[str, Any]:
        assert cli.main(["query", *argv, *READER_FLAGS, "--json"]) == 0
        return json.loads(capsys.readouterr().out)

    acl = ["engram-reader", "engram-editor", "engram-admin"]
    assert read("expand", LEDGER, "--edges", "DEPENDS_ON", "--hops", "1", "--limit", "1") == {
        "anchor": {
            "path": LEDGER,
            "title": "Ledger Service",
            "type": "Entity",
            "status": "stable",
            "trust_tier": "trusted",
            "tenant": "default",
            "acl": acl,
            "valid_from": None,
            "valid_to": None,
        },
        "hops": 1,
        "edge_types": ["DEPENDS_ON"],
        "limit": 1,
        "count": 1,
        "neighbors": [
            {
                "path": "/wiki/concepts/idempotent-webhook-delivery.md",
                "label": "Document",
                "title": "Idempotent webhook delivery",
                "type": "Concept",
                "status": "stable",
                "trust_tier": "trusted",
                "tenant": "default",
                "hops": 1,
                "chain": [{**EDGE, "from": "/wiki/concepts/idempotent-webhook-delivery.md"}],
            }
        ],
    }
    assert read("path", GATEWAY, LEDGER, "--edges", "DEPENDS_ON") == {
        "from": GATEWAY,
        "to": LEDGER,
        "max_hops": 5,
        "edge_types": ["DEPENDS_ON"],
        "found": True,
        "hops": 1,
        "nodes": [
            {"path": GATEWAY, "title": "Aurora Gateway", "label": "Document"},
            {"path": LEDGER, "title": "Ledger Service", "label": "Document"},
        ],
        "edges": [EDGE],
    }
    assert set(read("as-of", LEDGER, "--date", "2026-04-01")) == {
        "anchor", "as_of", "hops", "edge_types", "limit", "count", "neighbors",
    }
    assert set(read("analytics")) == {
        "document_count", "document_edge_count", "top_hubs", "cluster_count", "clusters",
        "asymmetric_contradictions", "supersession_issues", "asymmetric_same_as",
        "asymmetric_different_from",
    }


def test_query_text_output_is_unchanged(
    fresh: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.chdir(fresh)

    def read(*argv: str) -> str:
        assert cli.main(["query", *argv, *READER_FLAGS]) == 0
        return capsys.readouterr().out

    assert read("path", GATEWAY, LEDGER, "--edges", "DEPENDS_ON") == (
        f"Shortest path (1 hop(s)): {GATEWAY} -> {LEDGER}\n"
        f"  {GATEWAY} -[:DEPENDS_ON]-> {LEDGER}\n"
    )
    assert read("path", GATEWAY, LEDGER, "--edges", "CONTRADICTS") == (
        f"No path within 5 hops between {GATEWAY} and {LEDGER}\n"
    )
    assert read("expand", GATEWAY, "--edges", "DEPENDS_ON", "--hops", "1", "--limit", "2") == (
        f"expand {GATEWAY} (Entity, stable) [hops<=1, limit=2]: 2 neighbor(s)\n"
        f"  [1] {ADOPT_LIMITS} (Document/Decision): {ADOPT_LIMITS} -[:DEPENDS_ON]-> {GATEWAY}\n"
        "  [1] /wiki/decisions/0002-adaptive-sliding-window.md (Document/Decision): "
        f"/wiki/decisions/0002-adaptive-sliding-window.md -[:DEPENDS_ON]-> {GATEWAY}\n"
    )
