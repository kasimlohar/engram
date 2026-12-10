"""Tests for validate --file, engram hook, engram integrate, and agent kit invariants."""

from __future__ import annotations

import io
import json
from pathlib import Path
import re
import shutil
import subprocess

import pytest

from engram import cli
from engram import hook
from engram import integrate
from engram import validate as v

REPO_ROOT = Path(__file__).resolve().parents[1]
INTEGRATIONS_DIR = REPO_ROOT / "integrations"


def _run_hook_with_stdin(
    monkeypatch: pytest.MonkeyPatch,
    argv: list[str],
    payload: dict[str, object] | str,
) -> int:
    raw = payload if isinstance(payload, str) else json.dumps(payload)
    monkeypatch.setattr("sys.stdin", io.StringIO(raw))
    return cli.main(["hook", *argv])


def test_validate_single_file_fast_path(vault_copy: Path) -> None:
    good = vault_copy / "wiki" / "entities" / "aurora-gateway.md"
    code, report, summary = v.validate_single_file(good)
    assert code == 0, report.errors
    assert summary["file"] == "/wiki/entities/aurora-gateway.md"

    bad = vault_copy / "wiki" / "entities" / "broken-node.md"
    bad.write_text("---\ntype: Entity\ntitle: \"Broken\"\n---\n\n[dead](/wiki/missing.md)\n", encoding="utf-8")
    code_bad, rep_bad, _ = v.validate_single_file(bad)
    assert code_bad == 1
    assert any("missing required" in m or "does not resolve" in m for _, m in rep_bad.errors)


@pytest.mark.parametrize(
    "rel_target",
    ["engram/_sources/raw.md", "engram/_archive/old.md"],
)
def test_hook_blocks_immutable_zones_with_platform_contracts(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
    rel_target: str,
) -> None:
    target = str(tmp_path / rel_target)

    # Claude Code: exit code 2 + stderr
    rc_claude = _run_hook_with_stdin(
        monkeypatch,
        ["claude", "--event", "pre-write"],
        {"hook_event_name": "PreToolUse", "tool_name": "Write", "tool_input": {"file_path": target}},
    )
    cap_claude = capsys.readouterr()
    assert rc_claude == 2
    assert "immutable" in cap_claude.err.lower()

    # Antigravity: stdout {"decision": "terminate", "errorMessage": ...} + exit 0
    rc_agy = _run_hook_with_stdin(
        monkeypatch,
        ["antigravity", "--event", "pre-write"],
        {"hookEventName": "PreToolUse", "toolCall": {"name": "write_file", "args": {"TargetFile": target}}},
    )
    cap_agy = capsys.readouterr()
    assert rc_agy == 0
    agy_out = json.loads(cap_agy.out)
    assert agy_out["decision"] == "terminate"
    assert "immutable" in agy_out["errorMessage"].lower()

    # OpenCode: non-zero exit + stderr
    rc_oc = _run_hook_with_stdin(
        monkeypatch,
        ["opencode", "--event", "pre-write"],
        {"event": "pre-write", "args": {"filePath": target}},
    )
    cap_oc = capsys.readouterr()
    assert rc_oc != 0
    assert "immutable" in cap_oc.err.lower()


def test_hook_passes_non_engram_files_and_reports_post_write_diagnostics(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
) -> None:
    # Fast-path outside vault -> exit 0
    for platform in ("claude", "antigravity", "opencode"):
        rc = _run_hook_with_stdin(
            monkeypatch,
            [platform, "--event", "pre-write"],
            {"tool_input": {"file_path": str(tmp_path / "src" / "app.py")}, "toolCall": {"args": {"TargetFile": "src/app.py"}}, "args": {"filePath": "src/app.py"}},
        )
        assert rc == 0

    # PostToolUse on invalid engram/wiki/ file reports concise single-file diagnostics
    vault_dir = tmp_path / "engram"
    shutil.copytree(REPO_ROOT / "examples" / "demo-vault", vault_dir)
    invalid_wiki = vault_dir / "wiki" / "concepts" / "bad-post-edit.md"
    invalid_wiki.write_text(
        "---\ntype: Concept\ntitle: \"Bad\"\n---\n\n[broken](/wiki/nope.md)\n",
        encoding="utf-8",
    )

    rc_post = _run_hook_with_stdin(
        monkeypatch,
        ["claude", "--event", "post-write"],
        {
            "hook_event_name": "PostToolUse",
            "cwd": str(tmp_path),
            "tool_input": {"file_path": str(invalid_wiki)},
        },
    )
    captured = capsys.readouterr()
    assert rc_post == 0
    assert "ERROR" in captured.err
    assert "does not resolve" in captured.err or "missing required" in captured.err
    hook_json = json.loads(captured.out)
    assert "additionalContext" in hook_json["hookSpecificOutput"]


def test_hook_compact_reminder(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    rc = _run_hook_with_stdin(monkeypatch, ["claude", "--event", "compact"], {"source": "compact"})
    out = capsys.readouterr().out.strip().splitlines()
    assert rc == 0
    assert len(out) == 2
    assert "engram/" in out[0]
    assert "engram" in out[0]


def test_integrate_dry_run_idempotency_and_collision_handling(tmp_path: Path) -> None:
    # Seed pre-existing user files to confirm non-destructive merging
    (tmp_path / "CLAUDE.md").write_text("# Existing project rules\n", encoding="utf-8")
    (tmp_path / ".claude").mkdir()
    (tmp_path / ".claude" / "settings.json").write_text(
        json.dumps({"hooks": {"PreToolUse": [{"matcher": "Bash", "hooks": [{"type": "command", "command": "echo keep-me"}]}]}}),
        encoding="utf-8",
    )

    dry = integrate.integrate("claude", scope="project", root=tmp_path, dry_run=True)
    assert any(a["action"] == "patch" for a in dry["actions"])
    assert not (tmp_path / ".claude" / "skills").exists()

    # Install Claude Code
    res_claude = integrate.integrate("claude", scope="project", root=tmp_path)
    assert (tmp_path / "CLAUDE.md").read_text(encoding="utf-8") == "# Existing project rules\n"
    assert (tmp_path / "CLAUDE.engram.md").is_file()
    ingest_skill = (tmp_path / ".claude" / "skills" / "engram-ingest" / "SKILL.md").read_text(encoding="utf-8")
    dream_skill = (tmp_path / ".claude" / "skills" / "engram-dream" / "SKILL.md").read_text(encoding="utf-8")
    assert "disable-model-invocation: true" in ingest_skill
    assert "disable-model-invocation: true" in dream_skill

    merged_settings = json.loads((tmp_path / ".claude" / "settings.json").read_text(encoding="utf-8"))
    pre_matchers = [e["matcher"] for e in merged_settings["hooks"]["PreToolUse"]]
    assert "Bash" in pre_matchers and "Edit|Write" in pre_matchers

    # Install OpenCode -> must detect .claude/skills and skip duplicating .agents/skills/
    res_oc = integrate.integrate("opencode", scope="project", root=tmp_path)
    assert any("reusing" in w.lower() or "skipping duplicate" in w.lower() for w in res_oc["warnings"])
    assert not (tmp_path / ".agents" / "skills" / "engram" / "SKILL.md").exists()
    assert (tmp_path / ".opencode" / "commands" / "engram" / "validate.md").is_file()
    assert (tmp_path / ".opencode" / "plugins" / "engram.js").is_file()

    # Idempotent re-run of Antigravity & Claude Code
    integrate.integrate("antigravity", scope="project", root=tmp_path)
    res_again = integrate.integrate("all", scope="project", root=tmp_path)
    assert all(a["action"] in ("unchanged", "reuse_existing", "skip_existing") for a in res_again["actions"])


def test_integrate_git_hook_non_destructive(tmp_path: Path) -> None:
    subprocess.run(["git", "init", "-b", "main", str(tmp_path)], check=True, capture_output=True)
    res = integrate.integrate("claude", scope="project", root=tmp_path, with_git_hook=True)
    hook_file = tmp_path / ".git" / "hooks" / "post-commit"
    assert hook_file.is_file()
    assert "engram reindex" in hook_file.read_text(encoding="utf-8")
    assert res["warnings"] == [] or all("post-commit" not in w for w in res["warnings"])


def test_static_kit_invariants() -> None:
    # 1. Cursor integration removed
    assert not (INTEGRATIONS_DIR / "cursor").exists()

    # 2. Shared AGENTS snippet strictly <= 15 lines
    snippet_lines = (INTEGRATIONS_DIR / "common" / "AGENTS.snippet.md").read_text(encoding="utf-8").splitlines()
    assert len(snippet_lines) <= 15

    # 3. Antigravity rule has strict snake_case frontmatter and is well under 24 KB
    agy_rule = INTEGRATIONS_DIR / "antigravity" / "rules" / "engram.md"
    raw_rule = agy_rule.read_text(encoding="utf-8")
    assert agy_rule.stat().st_size < 24_000
    fm_text, _ = v.split_frontmatter(raw_rule)
    assert fm_text is not None
    fm = v.parse_yaml(fm_text)
    assert fm["trigger"] == "glob"
    assert fm["globs"] == "engram/**/*.md"
    assert isinstance(fm["description"], str) and fm["description"].strip()

    # 4. Antigravity hooks.json uses write_file|edit_file
    agy_hooks = json.loads((INTEGRATIONS_DIR / "antigravity" / "hooks.json").read_text(encoding="utf-8"))
    assert agy_hooks["engram"]["PreToolUse"][0]["matcher"] == "write_file|edit_file"
    assert agy_hooks["engram"]["PostToolUse"][0]["matcher"] == "write_file|edit_file"

    # 5. Security check: no OpenCode command interpolates $ARGUMENTS or $1 inside !`...` blocks
    bang_cmd_re = re.compile(r"!`([^`]+)`")
    for cmd_md in (INTEGRATIONS_DIR / "opencode" / "commands" / "engram").glob("*.md"):
        content = cmd_md.read_text(encoding="utf-8")
        for match in bang_cmd_re.finditer(content):
            shell_snippet = match.group(1)
            assert "$ARGUMENTS" not in shell_snippet, f"Unsafe $ARGUMENTS in {cmd_md}"
            assert "$1" not in shell_snippet, f"Unsafe $1 in {cmd_md}"

    # 6. dream.md sets subagent: true and validate.md uses fixed !`engram validate`
    dream_fm_raw, _ = v.split_frontmatter(
        (INTEGRATIONS_DIR / "opencode" / "commands" / "engram" / "dream.md").read_text(encoding="utf-8")
    )
    assert dream_fm_raw is not None
    assert v.parse_yaml(dream_fm_raw).get("subagent") is True
    validate_md = (INTEGRATIONS_DIR / "opencode" / "commands" / "engram" / "validate.md").read_text(encoding="utf-8")
    assert "!`engram validate`" in validate_md
