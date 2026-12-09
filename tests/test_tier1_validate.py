"""Tier 1 tests: frontmatter, links, SHA-256 drift, staleness, log, AGENTS.md budget."""

from __future__ import annotations

from pathlib import Path

from engram import cli, validate as v


def test_tier1_init_and_validate_passes(tier1_vault: Path) -> None:
    assert cli.main(["validate", str(tier1_vault)]) == 0


def test_broken_link_detected(tier1_vault: Path) -> None:
    dec = tier1_vault / "wiki" / "decisions" / "0001-initial-vault.md"
    dec.write_text(
        dec.read_text(encoding="utf-8") + "\nBroken pointer: [missing](/wiki/concepts/does-not-exist.md).\n",
        encoding="utf-8",
    )
    assert cli.main(["validate", str(tier1_vault)]) == 1


def test_source_sha256_drift_detected(tier1_vault: Path) -> None:
    src = tier1_vault / "_sources" / "welcome.md"
    src.write_text(src.read_text(encoding="utf-8") + "\nMutated raw bytes!\n", encoding="utf-8")
    report = v.Report()
    node = tier1_vault / "wiki" / "decisions" / "0001-initial-vault.md"
    v.validate_node(node, tier1_vault, report, v.parse_time("2026-12-01") or v.datetime.now())
    assert any("SOURCE DRIFT" in msg for _, msg in report.errors)
    assert cli.main(["validate", str(tier1_vault)]) == 1


def test_stale_after_expiration(tier1_vault: Path) -> None:
    # Default starter uses +180d, so year 2100 triggers STALE deterministically
    assert cli.main(["validate", str(tier1_vault), "--now", "2100-01-01T00:00:00Z"]) == 1


def test_engram_log_and_lint(tier1_vault: Path) -> None:
    assert cli.main(["log", "--root", str(tier1_vault), "--action", "audit", "Verified starter note"]) == 0
    assert "Verified starter note" in (tier1_vault / "log.md").read_text(encoding="utf-8")
    assert cli.main(["lint", str(tier1_vault)]) == 0


def test_agents_instruction_ceiling_and_why_comment(tier1_vault: Path) -> None:
    agents = tier1_vault / "AGENTS.md"
    # Rule missing inline why-comment should fail
    agents.write_text("- Do something without rationale.\n", encoding="utf-8")
    rep = v.Report()
    v.validate_agents_budget(tier1_vault, rep, max_instructions=60)
    assert any("missing inline" in msg for _, msg in rep.errors)

    # Bloated instructions over limit should fail
    bloated = "\n".join(f"- Rule {i}: keep concise. Do thing {i}. Check {i}. <!-- why: test -->" for i in range(30))
    agents.write_text(bloated + "\n", encoding="utf-8")
    rep2 = v.Report()
    count, _ = v.validate_agents_budget(tier1_vault, rep2, max_instructions=60)
    assert count >= 60
    assert any("instruction budget exceeded" in msg for _, msg in rep2.errors)
