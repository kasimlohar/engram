"""Opt-in, idempotent, non-destructive installer for OpenCode, Claude Code, and Antigravity."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import shutil
import stat
import sys
from typing import Any

from .runtime import find_git_toplevel, find_integrations_dir

PLATFORMS = ("opencode", "claude", "antigravity", "all")
SCOPES = ("project", "user")
SKILL_NAMES = ("engram", "engram-ingest", "engram-validate", "engram-dream")
CLAUDE_MANUAL_ONLY_SKILLS = {"engram-ingest", "engram-dream"}


def _with_claude_frontmatter_flags(skill_name: str, text: str) -> str:
    if skill_name not in CLAUDE_MANUAL_ONLY_SKILLS:
        return text
    if "disable-model-invocation:" in text:
        return text
    if text.startswith("---\n"):
        idx = text.find("\n---\n", 4)
        if idx != -1:
            return text[:idx] + "\ndisable-model-invocation: true" + text[idx:]
    return text


def _record_action(
    actions: list[dict[str, str]],
    op: str,
    dest: Path,
    detail: str = "",
) -> None:
    actions.append({"action": op, "path": str(dest), "detail": detail})


def _write_text_safe(
    dest: Path,
    content: str,
    *,
    dry_run: bool,
    actions: list[dict[str, str]],
    skip_if_exists: bool = True,
    detail: str = "",
) -> bool:
    if dest.exists():
        existing = dest.read_text(encoding="utf-8", errors="replace")
        if existing == content:
            _record_action(actions, "unchanged", dest, detail or "already up to date")
            return False
        if skip_if_exists:
            _record_action(actions, "skip_existing", dest, detail or "existing file preserved")
            return False
    _record_action(actions, "create" if not dest.exists() else "update", dest, detail)
    if not dry_run:
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(content, encoding="utf-8", newline="\n")
    return True


def _merge_claude_settings(
    dest: Path,
    template_path: Path,
    *,
    dry_run: bool,
    actions: list[dict[str, str]],
) -> None:
    template_data = json.loads(template_path.read_text(encoding="utf-8"))
    if not dest.exists():
        rendered = json.dumps(template_data, indent=2) + "\n"
        _record_action(actions, "create", dest, "Claude Code hooks config")
        if not dry_run:
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text(rendered, encoding="utf-8", newline="\n")
        return

    try:
        current = json.loads(dest.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        fallback = dest.with_name("settings.engram.example.json")
        _write_text_safe(
            fallback,
            json.dumps(template_data, indent=2) + "\n",
            dry_run=dry_run,
            actions=actions,
            skip_if_exists=False,
            detail="existing settings.json invalid JSON; wrote example",
        )
        return

    if not isinstance(current, dict):
        return
    hooks = current.setdefault("hooks", {})
    if not isinstance(hooks, dict):
        return

    changed = False
    for event_name, entries in template_data.get("hooks", {}).items():
        event_list = hooks.setdefault(event_name, [])
        if not isinstance(event_list, list):
            continue
        for new_entry in entries:
            new_cmds = {h.get("command") for h in new_entry.get("hooks", []) if isinstance(h, dict)}
            already = any(
                isinstance(existing_entry, dict)
                and existing_entry.get("matcher") == new_entry.get("matcher")
                and any(
                    isinstance(h, dict) and h.get("command") in new_cmds
                    for h in existing_entry.get("hooks", [])
                )
                for existing_entry in event_list
            )
            if not already:
                event_list.append(new_entry)
                changed = True

    if changed:
        _record_action(actions, "patch", dest, "merged engram hooks into existing settings.json")
        if not dry_run:
            dest.write_text(json.dumps(current, indent=2) + "\n", encoding="utf-8", newline="\n")
    else:
        _record_action(actions, "unchanged", dest, "engram hooks already present")


def _merge_antigravity_hooks(
    dest: Path,
    template_path: Path,
    *,
    dry_run: bool,
    actions: list[dict[str, str]],
) -> None:
    template_data = json.loads(template_path.read_text(encoding="utf-8"))
    if not dest.exists():
        _record_action(actions, "create", dest, "Antigravity hooks.json")
        if not dry_run:
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text(json.dumps(template_data, indent=2) + "\n", encoding="utf-8", newline="\n")
        return

    try:
        current = json.loads(dest.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        fallback = dest.with_name("hooks.engram.example.json")
        _write_text_safe(
            fallback,
            json.dumps(template_data, indent=2) + "\n",
            dry_run=dry_run,
            actions=actions,
            skip_if_exists=False,
            detail="existing hooks.json invalid JSON; wrote example",
        )
        return

    if not isinstance(current, dict):
        return
    if "engram" in current:
        _record_action(actions, "unchanged", dest, "engram hook block already present")
        return

    current["engram"] = template_data["engram"]
    _record_action(actions, "patch", dest, "merged engram hook block into existing hooks.json")
    if not dry_run:
        dest.write_text(json.dumps(current, indent=2) + "\n", encoding="utf-8", newline="\n")


def _install_root_pointer(
    base_dir: Path,
    int_dir: Path,
    *,
    dry_run: bool,
    actions: list[dict[str, str]],
    warnings: list[str],
) -> None:
    snippet_src = int_dir / "common" / "AGENTS.snippet.md"
    snippet_text = snippet_src.read_text(encoding="utf-8")
    agents_md = base_dir / "AGENTS.md"
    if not agents_md.exists():
        _write_text_safe(
            agents_md,
            snippet_text,
            dry_run=dry_run,
            actions=actions,
            detail="shared root pointer (<=15 lines)",
        )
    else:
        existing = agents_md.read_text(encoding="utf-8", errors="replace")
        if "engram" in existing.casefold():
            _record_action(actions, "unchanged", agents_md, "existing AGENTS.md already references engram")
        else:
            example_dest = base_dir / "AGENTS.engram.snippet.md"
            _write_text_safe(
                example_dest,
                snippet_text,
                dry_run=dry_run,
                actions=actions,
                skip_if_exists=False,
                detail="existing AGENTS.md preserved; append snippet manually",
            )
            warnings.append(
                f"Existing {agents_md} was not modified; append {example_dest.name} if desired."
            )


def _install_git_hook(
    base_dir: Path,
    int_dir: Path,
    *,
    dry_run: bool,
    actions: list[dict[str, str]],
    warnings: list[str],
) -> None:
    git_top = find_git_toplevel(base_dir)
    if git_top is None:
        warnings.append(f"--with-git-hook skipped: {base_dir} is not inside a Git repository.")
        return
    hook_src = int_dir / "common" / "post-commit"
    hook_text = hook_src.read_text(encoding="utf-8")
    hook_dest = git_top / ".git" / "hooks" / "post-commit"
    if hook_dest.exists():
        existing = hook_dest.read_text(encoding="utf-8", errors="replace")
        if "engram reindex" in existing:
            _record_action(actions, "unchanged", hook_dest, "Git post-commit hook already installed")
            return
        alt_dest = git_top / ".git" / "hooks" / "post-commit.engram"
        _write_text_safe(
            alt_dest,
            hook_text,
            dry_run=dry_run,
            actions=actions,
            skip_if_exists=False,
            detail="existing post-commit hook preserved; invoke manually",
        )
        warnings.append(f"Existing {hook_dest} preserved; see {alt_dest}.")
        return

    _record_action(actions, "create", hook_dest, "background post-commit reindex hook")
    if not dry_run:
        hook_dest.parent.mkdir(parents=True, exist_ok=True)
        hook_dest.write_text(hook_text, encoding="utf-8", newline="\n")
        if os.name != "nt":
            hook_dest.chmod(hook_dest.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)


def _claude_skills_exist(claude_skills_dir: Path, actions: list[dict[str, str]]) -> bool:
    planned_paths = {a["path"] for a in actions if a["action"] in ("create", "update", "unchanged")}
    for name in SKILL_NAMES:
        skill_file = claude_skills_dir / name / "SKILL.md"
        if skill_file.is_file() or str(skill_file) in planned_paths:
            return True
    return False


def integrate(
    platform: str,
    *,
    scope: str = "project",
    root: Path | None = None,
    dry_run: bool = False,
    with_git_hook: bool = False,
) -> dict[str, Any]:
    if platform not in PLATFORMS:
        raise ValueError(f"Unsupported platform {platform!r}; expected one of {PLATFORMS}")
    if scope not in SCOPES:
        raise ValueError(f"Unsupported scope {scope!r}; expected one of {SCOPES}")

    int_dir = find_integrations_dir()
    skills_src_root = int_dir / "common" / "skills"
    project_root = (root or Path.cwd()).resolve()
    home = Path.home().resolve()

    claude_base = project_root / ".claude" if scope == "project" else home / ".claude"
    claude_skills_dir = claude_base / "skills"
    agents_skills_dir = (
        project_root / ".agents" / "skills" if scope == "project" else home / ".agents" / "skills"
    )
    opencode_dir = (
        project_root / ".opencode" if scope == "project" else home / ".config" / "opencode"
    )
    antigravity_dir = (
        project_root / ".agents" if scope == "project" else home / ".gemini" / "config"
    )

    targets = ["claude", "opencode", "antigravity"] if platform == "all" else [platform]
    actions: list[dict[str, str]] = []
    warnings: list[str] = []

    if scope == "project":
        _install_root_pointer(
            project_root, int_dir, dry_run=dry_run, actions=actions, warnings=warnings
        )

    if "claude" in targets:
        for name in SKILL_NAMES:
            src_skill = skills_src_root / name / "SKILL.md"
            text = _with_claude_frontmatter_flags(name, src_skill.read_text(encoding="utf-8"))
            _write_text_safe(
                claude_skills_dir / name / "SKILL.md",
                text,
                dry_run=dry_run,
                actions=actions,
                skip_if_exists=False,
                detail="Claude Code skill",
            )
        _merge_claude_settings(
            claude_base / "settings.json",
            int_dir / "claude-code" / "settings.example.json",
            dry_run=dry_run,
            actions=actions,
        )
        claude_md = project_root / "CLAUDE.md"
        if scope == "project" and claude_md.exists():
            existing_claude = claude_md.read_text(encoding="utf-8", errors="replace")
            if "engram" not in existing_claude.casefold():
                snippet_claude = (int_dir / "claude-code" / "CLAUDE.md").read_text(encoding="utf-8")
                _write_text_safe(
                    project_root / "CLAUDE.engram.md",
                    snippet_claude,
                    dry_run=dry_run,
                    actions=actions,
                    skip_if_exists=False,
                    detail="existing CLAUDE.md preserved; add 2-line pointer manually",
                )
                warnings.append("Existing CLAUDE.md preserved; see CLAUDE.engram.md.")
        mcp_src = int_dir / "claude-code" / "mcp.example.json"
        mcp_dest = (project_root if scope == "project" else claude_base) / "mcp.engram.example.json"
        _write_text_safe(
            mcp_dest,
            mcp_src.read_text(encoding="utf-8"),
            dry_run=dry_run,
            actions=actions,
            skip_if_exists=False,
            detail="optional qmd MCP config example",
        )

    if "opencode" in targets:
        cmd_src_dir = int_dir / "opencode" / "commands" / "engram"
        for cmd_file in sorted(cmd_src_dir.glob("*.md")):
            _write_text_safe(
                opencode_dir / "commands" / "engram" / cmd_file.name,
                cmd_file.read_text(encoding="utf-8"),
                dry_run=dry_run,
                actions=actions,
                skip_if_exists=False,
                detail=f"OpenCode /engram/{cmd_file.stem} command",
            )
        plugin_src = int_dir / "opencode" / "plugins" / "engram.js"
        _write_text_safe(
            opencode_dir / "plugins" / "engram.js",
            plugin_src.read_text(encoding="utf-8"),
            dry_run=dry_run,
            actions=actions,
            skip_if_exists=False,
            detail="OpenCode JS pre-write/post-write plugin shim",
        )
        oc_cfg_src = int_dir / "opencode" / "opencode.example.jsonc"
        oc_cfg_dest = (project_root if scope == "project" else opencode_dir) / "opencode.example.jsonc"
        _write_text_safe(
            oc_cfg_dest,
            oc_cfg_src.read_text(encoding="utf-8"),
            dry_run=dry_run,
            actions=actions,
            skip_if_exists=False,
            detail="optional OpenCode qmd MCP config example",
        )

        # Prevent duplicate-skill collision: OpenCode scans both .agents/skills/ and .claude/skills/.
        if _claude_skills_exist(claude_skills_dir, actions):
            warnings.append(
                f"Detected engram skills in {claude_skills_dir}; reusing them for OpenCode and "
                f"skipping duplicate copies in {agents_skills_dir}."
            )
            _record_action(
                actions,
                "reuse_existing",
                claude_skills_dir,
                "skipped duplicate .agents/skills/ to avoid OpenCode skill name collision",
            )
        else:
            for name in SKILL_NAMES:
                src_skill = skills_src_root / name / "SKILL.md"
                _write_text_safe(
                    agents_skills_dir / name / "SKILL.md",
                    src_skill.read_text(encoding="utf-8"),
                    dry_run=dry_run,
                    actions=actions,
                    skip_if_exists=False,
                    detail="OpenCode / shared agent skill",
                )

    if "antigravity" in targets:
        rule_src = int_dir / "antigravity" / "rules" / "engram.md"
        _write_text_safe(
            antigravity_dir / "rules" / "engram.md",
            rule_src.read_text(encoding="utf-8"),
            dry_run=dry_run,
            actions=actions,
            skip_if_exists=False,
            detail="Antigravity glob-triggered engram rule",
        )
        _merge_antigravity_hooks(
            antigravity_dir / "hooks.json",
            int_dir / "antigravity" / "hooks.json",
            dry_run=dry_run,
            actions=actions,
        )
        agy_mcp_src = int_dir / "antigravity" / "mcp_config.example.json"
        _write_text_safe(
            antigravity_dir / "mcp_config.example.json",
            agy_mcp_src.read_text(encoding="utf-8"),
            dry_run=dry_run,
            actions=actions,
            skip_if_exists=False,
            detail="optional Antigravity qmd MCP config example",
        )

        # Avoid creating duplicate skill names if both Claude Code and OpenCode are active.
        opencode_active = "opencode" in targets or (opencode_dir / "plugins" / "engram.js").exists()
        if scope == "project" and opencode_active and _claude_skills_exist(claude_skills_dir, actions):
            warnings.append(
                f"Skipped duplicate Antigravity copies in {antigravity_dir / 'skills'} because "
                f"OpenCode and Claude Code share {claude_skills_dir}."
            )
        else:
            agy_skills_dir = antigravity_dir / "skills"
            for name in SKILL_NAMES:
                src_skill = skills_src_root / name / "SKILL.md"
                _write_text_safe(
                    agy_skills_dir / name / "SKILL.md",
                    src_skill.read_text(encoding="utf-8"),
                    dry_run=dry_run,
                    actions=actions,
                    skip_if_exists=False,
                    detail="Antigravity agent skill",
                )

    if with_git_hook:
        _install_git_hook(
            project_root, int_dir, dry_run=dry_run, actions=actions, warnings=warnings
        )

    return {
        "platform": platform,
        "scope": scope,
        "root": str(project_root),
        "dry_run": dry_run,
        "actions": actions,
        "warnings": warnings,
    }


def add_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "platform",
        choices=PLATFORMS,
        help="Target agent integration to install",
    )
    parser.add_argument(
        "--scope",
        choices=SCOPES,
        default="project",
        help="Install into current project (default) or user home config",
    )
    parser.add_argument(
        "--root",
        type=Path,
        default=Path("."),
        help="Project root directory for --scope project (default: current directory)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Preview files to create or patch without modifying disk",
    )
    parser.add_argument(
        "--with-git-hook",
        action="store_true",
        help="Also install detached background Git post-commit reindex hook",
    )
    parser.add_argument("--json", action="store_true")


def run(args: argparse.Namespace) -> int:
    try:
        res = integrate(
            args.platform,
            scope=args.scope,
            root=args.root,
            dry_run=args.dry_run,
            with_git_hook=args.with_git_hook,
        )
    except (ValueError, FileNotFoundError, OSError) as exc:
        print(f"integrate: {exc}", file=sys.stderr)
        return 1

    if args.json:
        print(json.dumps(res, indent=2))
        return 0

    mode = "dry-run" if res["dry_run"] else "installed"
    print(f"engram integrate ({mode}, platform={res['platform']}, scope={res['scope']}):")
    for act in res["actions"]:
        detail = f" ({act['detail']})" if act["detail"] else ""
        print(f"  [{act['action']}] {act['path']}{detail}")
    for warn in res["warnings"]:
        print(f"  WARN: {warn}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Install opt-in engram integrations for OpenCode, Claude Code, and Antigravity."
    )
    add_arguments(parser)
    return run(parser.parse_args(argv))


if __name__ == "__main__":
    raise SystemExit(main())
