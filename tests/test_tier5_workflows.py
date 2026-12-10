"""Tests for Tier 5 workflows: Error Book, Dreaming, Attestation, Catalog, Merge Queue, Reindex, and Benchmark."""

from __future__ import annotations

from pathlib import Path
import subprocess

import pytest

from engram import attest
from engram import benchmark
from engram import cli
from engram import consolidate
from engram import dream
from engram import error_book as eb
from engram import export_catalog
from engram import merge_queue
from engram import reindex
from engram import validate as v


def test_error_book_five_stage_retirement_loop(vault_copy: Path) -> None:
    # Discover twice -> hits recurrence_threshold=2 and auto-constrains
    e1 = eb.discover_error(
        vault_copy,
        "deterministic",
        "missing_footnote_ref",
        "Body footnote missing from sources[]",
        scope="consolidation",
        evidence="/wiki/entities/aurora-gateway.md",
    )
    assert e1["status"] == "discovered"
    e2 = eb.discover_error(
        vault_copy,
        "deterministic",
        "missing_footnote_ref",
        "Body footnote missing from sources[]",
        scope="consolidation",
    )
    assert e2["status"] == "constrained"

    activated = eb.attribute_and_constrain(
        vault_copy,
        error_id=e2["id"],
        verify_target_runs=2,
    )
    assert len(activated) == 1
    assert activated[0]["status"] == "active"

    # Inject returns the active constraint
    active = eb.active_constraints(vault_copy, scope="consolidation")
    assert any(c["id"] == e2["id"] for c in active)
    banner = eb.format_injected_prompt(active, "consolidation")
    assert "<<<ERROR_BOOK_CONSTRAINTS" in banner

    # 1 clean run -> streak 1/2, then a failure resets streak, then 2 clean runs -> closed
    r1 = eb.verify_and_close(vault_copy, scope="consolidation")
    assert e2["id"] in r1["progressed"]

    r_reset = eb.verify_and_close(vault_copy, scope="consolidation", failed_causes={"missing_footnote_ref"})
    assert e2["id"] in r_reset["reset"]

    eb.verify_and_close(vault_copy, scope="consolidation")
    r_close = eb.verify_and_close(vault_copy, scope="consolidation")
    assert e2["id"] in r_close["closed"]
    assert not any(c["id"] == e2["id"] for c in eb.active_constraints(vault_copy, scope="consolidation"))


def test_dream_repairs_broken_link_and_flags_size_budget(vault_copy: Path) -> None:
    target = vault_copy / "wiki" / "entities" / "aurora-gateway.md"
    text = target.read_text(encoding="utf-8")
    target.write_text(
        text.replace("/wiki/entities/ledger-service.md", "/wiki/entities/ledger-servic.md"),
        encoding="utf-8",
    )
    res = dream.run_dream_pass(
        vault_copy,
        use_worktree=False,
        repair=True,
        max_page_bytes=200,
    )
    assert len(res["repairs_applied"]) == 1
    assert res["broken_links"] == []
    assert len(res["size_budgets"]["bloated_pages"]) >= 1


def test_attestation_create_and_verify(vault_copy: Path) -> None:
    rec, saved = attest.create_attestation(
        vault_copy,
        executor_id="process:test-runner",
        command="egress read /wiki/entities/aurora-gateway.md",
        attester_id="process:test-attest",
        attester_resource="engram://runtime/test",
        linked_nodes=["/wiki/entities/aurora-gateway.md"],
        output_text="sample output",
    )
    assert saved is not None and saved.is_file()
    ok, errs = attest.verify_attestation(vault_copy, saved)
    assert ok, errs

    # Tamper receipt -> fails verification
    raw = saved.read_text(encoding="utf-8").replace("sample output", "tampered")
    # Modify output_sha256 to simulate tampering
    tampered = saved.read_text(encoding="utf-8").replace(
        rec["executor"]["output_sha256"], "0" * 64
    )
    saved.write_text(tampered, encoding="utf-8")
    ok_bad, errs_bad = attest.verify_attestation(vault_copy, saved)
    assert not ok_bad
    assert any("receipt digest mismatch" in e for e in errs_bad)


def test_export_catalog_filters_verified_and_tenant(demo_vault_root: Path) -> None:
    bundle_default = export_catalog.export_bundle(demo_vault_root, tenant="default")
    paths_default = {e["path"] for e in bundle_default["entries"]}
    assert "/wiki/entities/aurora-gateway.md" in paths_default
    assert "/wiki/entities/partner-settlement-keys.md" not in paths_default
    assert "/wiki/decisions/0001-adopt-token-bucket-limits.md" not in paths_default

    bundle_partner = export_catalog.export_bundle(demo_vault_root, tenant="partner-alpha")
    assert [e["path"] for e in bundle_partner["entries"]] == ["/wiki/entities/partner-settlement-keys.md"]


def test_consolidate_and_merge_queue_in_temp_git_repo(vault_copy: Path) -> None:
    # Resolve the intentional conflict in vault_copy so write_gate --ci passes cleanly
    conflict_page = vault_copy / "wiki" / "concepts" / "cache-invalidation-strategy.md"
    conflict_text = conflict_page.read_text(encoding="utf-8")
    conflict_page.write_text(
        conflict_text.replace(
            "active for up to 5 minutes.",
            "active for up to 5 minutes.\n> Resolution: Use Redis Pub/Sub invalidation with 15s fallback TTL.",
        ),
        encoding="utf-8",
    )

    subprocess.run(["git", "init", "-b", "main", str(vault_copy)], check=True, capture_output=True)
    subprocess.run(["git", "-C", str(vault_copy), "config", "user.email", "test@example.com"], check=True)
    subprocess.run(["git", "-C", str(vault_copy), "config", "user.name", "Test User"], check=True)
    subprocess.run(["git", "-C", str(vault_copy), "add", "-A"], check=True)
    subprocess.run(["git", "-C", str(vault_copy), "commit", "-m", "init"], check=True, capture_output=True)

    # Create a writer branch modifying only an owned entity
    subprocess.run(["git", "-C", str(vault_copy), "checkout", "-b", "agent/update-ledger"], check=True, capture_output=True)
    ledger = vault_copy / "wiki" / "entities" / "ledger-service.md"
    ledger.write_text(ledger.read_text(encoding="utf-8") + "\nAdditional audited note.\n", encoding="utf-8")
    subprocess.run(["git", "-C", str(vault_copy), "commit", "-am", "update ledger"], check=True, capture_output=True)
    subprocess.run(["git", "-C", str(vault_copy), "checkout", "main"], check=True, capture_output=True)

    # Wrong --owns must be rejected
    with pytest.raises(PermissionError):
        merge_queue.run_merge_queue(
            vault_copy,
            branch="agent/update-ledger",
            target="main",
            owns="wiki/entities/aurora-gateway.md",
            dry_run=True,
        )

    # Correct --owns integrates cleanly via ff-only
    merged = merge_queue.run_merge_queue(
        vault_copy,
        branch="agent/update-ledger",
        target="main",
        owns="wiki/entities/ledger-service.md",
        mode="ff-only",
    )
    assert merged["merged"] is True

    # Isolated worktree consolidation passes validate cleanly
    cons = consolidate.run_consolidate(vault_copy, mode="lint")
    assert cons["validation_passed"] is True


def test_reindex_prints_hint_when_qmd_missing(
    demo_vault_root: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr("engram.reindex.check_qmd", lambda: None)
    monkeypatch.delenv("QMD_SKIP_REINDEX", raising=False)
    rc = cli.main(["reindex", "--root", str(demo_vault_root), "--skip-neo4j"])
    assert rc == 1
    assert "npm install -g @tobilu/qmd" in capsys.readouterr().err


def test_bench_baseline_grep_runs_cleanly_against_demo_vault(
    demo_vault_root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    metrics_file = demo_vault_root / "metrics.jsonl"
    existed_before = metrics_file.exists()

    rc = cli.main(["bench", "--root", str(demo_vault_root), "--baseline", "grep", "--dry-run"])
    assert rc == 0
    out = capsys.readouterr().out
    assert "engram_stack" in out
    assert "baseline_grep" in out
    if not existed_before:
        assert not metrics_file.exists()
