"""Tests for frontmatter/LinkML schema validation, links, SHA-256 drift, .claims/, hygiene, and init."""

from __future__ import annotations

import json
from pathlib import Path

from engram import cli
from engram import validate as v


def test_demo_vault_validates_cleanly(demo_vault_root: Path) -> None:
    code, report, summary = v.validate_vault(demo_vault_root)
    assert code == 0, f"Unexpected errors: {report.errors}"
    assert 10 <= summary["nodes"] <= 15
    assert summary["orphans"] == 0
    assert summary["duplicate_groups"] == 0
    assert summary["open_conflicts"] == 1
    assert summary["stale_claims"] == 0
    assert summary["agents_instructions"] < v.MAX_AGENTS_INSTRUCTIONS


def test_fresh_init_vault_validates_cleanly(fresh_vault: Path) -> None:
    code, report, summary = v.validate_vault(fresh_vault)
    assert code == 0, f"Unexpected errors on fresh init: {report.errors}"
    assert summary["nodes"] == 0


def test_compile_schema_check_passes_and_detects_drift(vault_copy: Path) -> None:
    assert cli.main(["compile-schema", "--root", str(vault_copy), "--check"]) == 0
    schema_json = vault_copy / "schema" / "engram.schema.json"
    schema_json.write_text("{}\n", encoding="utf-8")
    assert cli.main(["compile-schema", "--root", str(vault_copy), "--check"]) == 1
    assert cli.main(["compile-schema", "--root", str(vault_copy)]) == 0
    assert cli.main(["compile-schema", "--root", str(vault_copy), "--check"]) == 0


def test_schema_rejects_missing_governance_fields(vault_copy: Path) -> None:
    bad_page = vault_copy / "wiki" / "concepts" / "bad-node.md"
    bad_page.write_text(
        "---\n"
        "type: Concept\n"
        "title: \"Missing governance\"\n"
        "status: draft\n"
        "generated:\n"
        "  by: tester\n"
        "  at: 2026-03-05T10:00:00Z\n"
        "stale_after: 2027-06-01\n"
        "sources: []\n"
        "---\n\nBody.\n",
        encoding="utf-8",
    )
    code, report, _ = v.validate_vault(vault_copy)
    assert code == 1
    assert any("trust_tier" in msg or "tenant" in msg for _, msg in report.errors)


def test_broken_and_escaping_links_fail(vault_copy: Path) -> None:
    target = vault_copy / "wiki" / "entities" / "aurora-gateway.md"
    text = target.read_text(encoding="utf-8")
    target.write_text(
        text + "\nSee [broken](/wiki/entities/does-not-exist.md) and [escape](/../../etc/passwd).\n",
        encoding="utf-8",
    )
    code, report, _ = v.validate_vault(vault_copy)
    assert code == 1
    msgs = [m for _, m in report.errors]
    assert any("does not resolve" in m for m in msgs)
    assert any("escapes the engram bundle root" in m for m in msgs)


def test_source_sha256_and_claims_span_drift_fail(vault_copy: Path) -> None:
    src = vault_copy / "_sources" / "2026-01-10-aurora-architecture-rfc.md"
    lines = src.read_text(encoding="utf-8").splitlines()
    lines[22] = "The Ledger Service processes double-entry settlement postings over PostgreSQL 17."
    src.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")

    code, report, summary = v.validate_vault(vault_copy)
    assert code == 1
    assert summary["stale_claims"] >= 1
    msgs = [m for _, m in report.errors]
    assert any("SOURCE DRIFT:" in m for m in msgs)
    assert any("STALE: claim" in m for m in msgs)
    assert any("CLAIMS DISCIPLINE:" in m for m in msgs)


def test_orphan_and_duplicate_detection(vault_copy: Path) -> None:
    rfc_sha = v.sha256_file(vault_copy / "_sources" / "2026-01-10-aurora-architecture-rfc.md")
    dup_node = vault_copy / "wiki" / "entities" / "aurora-proxy.md"
    dup_node.write_text(
        "---\n"
        "type: Entity\n"
        "title: \"Aurora Gateway\"\n"
        "status: draft\n"
        "generated:\n"
        "  by: tester\n"
        "  at: 2026-03-05T10:00:00Z\n"
        "trust_tier: trusted\n"
        "tenant: default\n"
        "acl:\n"
        "  - engram-reader\n"
        "stale_after: 2027-06-01\n"
        "sources:\n"
        "  - id: rfc014\n"
        "    resource: /_sources/2026-01-10-aurora-architecture-rfc.md\n"
        f"    sha256: {rfc_sha}\n"
        "---\n\nDuplicate candidate.[^rfc014]\n",
        encoding="utf-8",
    )
    _, report, summary = v.validate_vault(vault_copy)
    assert summary["orphans"] >= 1
    assert summary["duplicate_groups"] >= 1
    warn_msgs = [m for _, m in report.warnings]
    assert any("orphan page" in m for m in warn_msgs)
    assert any("duplicate candidate" in m for m in warn_msgs)


def test_agents_instruction_budget_enforced(vault_copy: Path) -> None:
    agents = vault_copy / "AGENTS.md"
    extra = "\n".join(
        f"- Rule {i} must hold. <!-- why: synthetic rule {i} -->" for i in range(160)
    )
    agents.write_text("# Rules\n\n" + extra + "\n", encoding="utf-8")
    code, report, _ = v.validate_vault(vault_copy)
    assert code == 1
    assert any("instruction budget exceeded" in m for _, m in report.errors)
