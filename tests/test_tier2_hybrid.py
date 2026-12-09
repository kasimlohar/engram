"""Tier 2 tests: upgrade, MOCs, orphans, duplicates, conflicts, BM25 fallback, hooks."""

from __future__ import annotations

from pathlib import Path

from conftest import init_git_repo
from engram import cli, scaffold, search, validate as v


def test_upgrade_tier1_to_tier2_preserves_notes(tier1_vault: Path) -> None:
    dec = tier1_vault / "wiki" / "decisions" / "0001-initial-vault.md"
    before = dec.read_text(encoding="utf-8")
    res = scaffold.upgrade_vault(tier1_vault, to_tier=2)
    assert res["to_tier"] == 2
    assert (tier1_vault / "wiki" / "mocs" / "overview.md").is_file()
    assert dec.read_text(encoding="utf-8") == before
    assert cli.main(["validate", str(tier1_vault)]) == 0


def test_hygiene_orphan_duplicate_and_conflict(tier1_vault: Path) -> None:
    scaffold.upgrade_vault(tier1_vault, to_tier=2)
    src_sha = v.sha256_file(tier1_vault / "_sources" / "welcome.md")
    base_fm = (
        "---\n"
        "type: Concept\n"
        'title: "Duplicate Concept"\n'
        "status: draft\n"
        "generated:\n"
        "  by: process:test\n"
        '  at: "2026-12-01T00:00:00Z"\n'
        'stale_after: "2099-01-01"\n'
        "sources:\n"
        "  - id: welcome\n"
        "    resource: /_sources/welcome.md\n"
        f"    sha256: {src_sha}\n"
        "---\n\n"
    )
    (tier1_vault / "wiki" / "concepts" / "dup-a.md").write_text(
        base_fm + "> CONFLICT: contradicting claim pending review.[^welcome]\n",
        encoding="utf-8",
    )
    (tier1_vault / "wiki" / "concepts" / "dup-b.md").write_text(
        base_fm + "Duplicate body.[^welcome]\n",
        encoding="utf-8",
    )

    rep = v.Report()
    nodes = list(v.iter_nodes(tier1_vault))
    links = list(v.iter_link_docs(tier1_vault))
    orphans, dup_groups, open_conflicts = v.validate_hygiene(tier1_vault, nodes, links, rep)
    assert orphans >= 2
    assert dup_groups >= 1
    assert open_conflicts == 1


def test_bm25_fallback_search_and_hook_install(tier1_vault: Path) -> None:
    scaffold.upgrade_vault(tier1_vault, to_tier=2)
    init_git_repo(tier1_vault)

    res = search.search_vault(tier1_vault, "SHA-256 provenance", prefer_qmd=False)
    assert res["backend"] == "bm25-stdlib"
    assert res["count"] >= 1
    assert any("0001-initial-vault.md" in h["path"] for h in res["hits"])

    idx = search.index_vault(tier1_vault, install_hook=True, skip_embed=True)
    assert idx["hook_installed"] is True
    assert (tier1_vault / ".git" / "hooks" / "post-commit").is_file()
    assert (tier1_vault / "scripts" / "reindex.sh").is_file()
