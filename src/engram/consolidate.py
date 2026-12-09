"""Cross-platform isolated Git worktree consolidation runner."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import getpass
import json
from pathlib import Path
import re
import subprocess
import sys
from typing import Any

from . import resolve as res_mod
from . import validate as v
from .runtime import find_git_toplevel


def _normalize_owned_paths(owns: str) -> list[str]:
    return [p.strip().lstrip("/") for p in owns.split(",") if p.strip()]


def _check_shared_summary_forbidden(owned_paths: list[str]) -> None:
    for p in owned_paths:
        if p == "log.md" or p == "AGENTS.md" or p.startswith("wiki/mocs/"):
            raise PermissionError(
                f"concurrency rule forbids parallel edits to shared summary file: {p}"
            )


def _changed_files(repo_root: Path, wt_dir: Path, rel_sub: Path) -> list[str]:
    proc = subprocess.run(
        ["git", "-C", str(wt_dir), "status", "--porcelain"],
        capture_output=True,
        text=True,
        check=True,
    )
    files: list[str] = []
    sub_prefix = "" if rel_sub == Path(".") else rel_sub.as_posix().rstrip("/") + "/"
    for line in proc.stdout.splitlines():
        if not line.strip():
            continue
        raw_path = line[3:].strip()
        if " -> " in raw_path:
            raw_path = raw_path.split(" -> ", 1)[1].strip()
        raw_path = raw_path.strip('"')
        if sub_prefix and raw_path.startswith(sub_prefix):
            raw_path = raw_path[len(sub_prefix) :]
        files.append(Path(raw_path).as_posix())
    _ = repo_root
    return files


def run_consolidate(
    root: Path,
    *,
    mode: str = "lint",
    branch: str = "",
    owns: str = "",
    writer_id: str = "",
    exec_cmd: str = "",
    keep_worktree: bool = False,
) -> dict[str, Any]:
    resolved = root.resolve()
    repo_root = find_git_toplevel(resolved)
    if repo_root is None:
        raise RuntimeError(f"{resolved} is not inside a Git repository")
    rel_sub = resolved.relative_to(repo_root)

    owned_paths = _normalize_owned_paths(owns)
    _check_shared_summary_forbidden(owned_paths)

    ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    branch_name = branch or f"consolidate/{mode}-{ts}"
    slug = re.sub(r"[^a-zA-Z0-9._-]+", "-", branch_name)
    wt_dir = repo_root / ".worktrees" / slug
    lock_dir = repo_root / ".git" / "engram-partitions"
    lock_file = lock_dir / f"{slug}.lock"
    (repo_root / ".worktrees").mkdir(parents=True, exist_ok=True)
    lock_dir.mkdir(parents=True, exist_ok=True)

    for owned in owned_paths:
        for existing_lock in lock_dir.glob("*.lock"):
            lines = existing_lock.read_text(encoding="utf-8", errors="ignore").splitlines()
            if owned in lines:
                raise PermissionError(f"partition conflict on {owned} (claimed by {existing_lock.name})")

    writer = writer_id or getpass.getuser()
    if owned_paths:
        lock_file.write_text("\n".join(owned_paths) + "\n", encoding="utf-8", newline="\n")
    else:
        lock_file.write_text(f"# writer={writer} mode={mode}\n", encoding="utf-8", newline="\n")

    work_vault = (wt_dir / rel_sub).resolve()
    changed: list[str] = []
    val_code = 0
    candidates: list[dict[str, Any]] = []
    try:
        subprocess.run(
            ["git", "-C", str(repo_root), "worktree", "add", "-b", branch_name, str(wt_dir), "HEAD"],
            check=True,
            capture_output=True,
            text=True,
        )
        candidates = res_mod.score_candidates(work_vault, use_neo4j=False)
        if exec_cmd:
            subprocess.run(exec_cmd, cwd=str(work_vault), shell=True, check=True)

        changed = _changed_files(repo_root, wt_dir, rel_sub)
        if owned_paths and changed:
            outside = [cf for cf in changed if cf not in owned_paths]
            if outside:
                raise PermissionError(
                    f"partition violation — modified {', '.join(outside)} outside --owns ({owns})"
                )

        val_code, _, _ = v.validate_vault(work_vault)
    finally:
        if lock_file.exists():
            lock_file.unlink()
        if not keep_worktree and wt_dir.exists():
            dirty = subprocess.run(
                ["git", "-C", str(wt_dir), "status", "--porcelain"],
                capture_output=True,
                text=True,
            ).stdout.strip()
            ahead_proc = subprocess.run(
                ["git", "-C", str(repo_root), "rev-list", "--count", f"HEAD..{branch_name}"],
                capture_output=True,
                text=True,
            )
            ahead = int(ahead_proc.stdout.strip() or "0") if ahead_proc.returncode == 0 else 0
            if not dirty and ahead == 0:
                subprocess.run(
                    ["git", "-C", str(repo_root), "worktree", "remove", "--force", str(wt_dir)],
                    capture_output=True,
                    text=True,
                )
                subprocess.run(
                    ["git", "-C", str(repo_root), "branch", "-D", branch_name],
                    capture_output=True,
                    text=True,
                )

    return {
        "branch": branch_name,
        "worktree": str(wt_dir) if wt_dir.exists() else None,
        "mode": mode,
        "changed_files": changed,
        "resolution_candidates": len(candidates),
        "validation_passed": val_code == 0,
    }


def add_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--root", type=Path, default=v.DEFAULT_ROOT)
    parser.add_argument("--mode", choices=["lint", "resolve", "repair"], default="lint")
    parser.add_argument("--branch", default="")
    parser.add_argument("--owns", default="", help="Comma-separated entity file paths owned by this writer")
    parser.add_argument("--writer-id", default="")
    parser.add_argument("--exec", dest="exec_cmd", default="", help="Optional command to execute inside worktree")
    parser.add_argument("--keep-worktree", action="store_true")
    parser.add_argument("--json", action="store_true")


def run(args: argparse.Namespace) -> int:
    try:
        res = run_consolidate(
            args.root,
            mode=args.mode,
            branch=args.branch,
            owns=args.owns,
            writer_id=args.writer_id,
            exec_cmd=args.exec_cmd,
            keep_worktree=args.keep_worktree,
        )
    except (PermissionError, RuntimeError, subprocess.CalledProcessError) as exc:
        print(f"consolidate: {exc}", file=sys.stderr)
        return 1

    if args.json:
        print(json.dumps(res, indent=2))
    else:
        print(
            f"consolidate: branch={res['branch']} changed={len(res['changed_files'])} "
            f"candidates={res['resolution_candidates']} validation_passed={res['validation_passed']}"
        )
    return 0 if res["validation_passed"] else 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Run isolated Git worktree consolidation with single-writer partitioning."
    )
    add_arguments(parser)
    return run(parser.parse_args(argv))


if __name__ == "__main__":
    raise SystemExit(main())
