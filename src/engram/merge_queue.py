"""Cross-platform Serialized Multi-Agent Merge Queue for engram worktrees."""

from __future__ import annotations

import argparse
import getpass
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
from typing import Any

from . import validate as v
from . import write_gate as wg
from .runtime import find_git_toplevel


def _find_branch_worktree(repo_root: Path, branch: str) -> Path | None:
    proc = subprocess.run(
        ["git", "-C", str(repo_root), "worktree", "list", "--porcelain"],
        capture_output=True,
        text=True,
        check=True,
    )
    target_ref = f"refs/heads/{branch}"
    cur_wt: Path | None = None
    for line in proc.stdout.splitlines():
        if line.startswith("worktree "):
            cur_wt = Path(line[len("worktree ") :].strip())
        elif line.startswith("branch ") and line[len("branch ") :].strip() == target_ref:
            return cur_wt
    return None


def _acquire_lock(lock_dir: Path, wait_seconds: int, writer: str, branch: str, target: str) -> None:
    deadline = time.monotonic() + max(0, wait_seconds)
    while True:
        try:
            lock_dir.mkdir(parents=True, exist_ok=False)
            break
        except FileExistsError:
            if time.monotonic() >= deadline:
                raise TimeoutError(
                    f"timed out waiting for merge queue lock {lock_dir} after {wait_seconds}s"
                )
            time.sleep(0.25)
    info = f"writer={writer}\nbranch={branch}\ntarget={target}\npid={os.getpid()}\n"
    (lock_dir / "owner.info").write_text(info, encoding="utf-8", newline="\n")


def _release_lock(lock_dir: Path) -> None:
    if lock_dir.exists():
        shutil.rmtree(lock_dir, ignore_errors=True)


def run_merge_queue(
    root: Path,
    *,
    branch: str,
    target: str = "main",
    owns: str = "",
    writer_id: str = "",
    mode: str = "ff-only",
    wait_seconds: int = 30,
    allow_shared_summary: bool = False,
    dry_run: bool = False,
) -> dict[str, Any]:
    if mode not in ("ff-only", "no-ff"):
        raise ValueError(f"invalid --mode: {mode!r}")

    resolved = root.resolve()
    repo_root = find_git_toplevel(resolved)
    if repo_root is None:
        raise RuntimeError(f"{resolved} is not inside a Git repository")
    rel_sub = resolved.relative_to(repo_root)
    sub_prefix = "" if rel_sub == Path(".") else rel_sub.as_posix().rstrip("/") + "/"

    lock_dir = repo_root / ".git" / "engram-merge-queue.lock.d"
    part_dir = repo_root / ".git" / "engram-partitions"
    part_dir.mkdir(parents=True, exist_ok=True)
    writer = writer_id or getpass.getuser()

    _acquire_lock(lock_dir, wait_seconds, writer, branch, target)
    try:
        diff_proc = subprocess.run(
            ["git", "-C", str(repo_root), "diff", "--name-only", f"{target}..{branch}"],
            capture_output=True,
            text=True,
            check=True,
        )
        raw_changed = [line.strip() for line in diff_proc.stdout.splitlines() if line.strip()]
        vault_changed = [
            cf[len(sub_prefix) :] if sub_prefix and cf.startswith(sub_prefix) else cf
            for cf in raw_changed
        ]
        owned_list = [o.strip().lstrip("/") for o in owns.split(",") if o.strip()]

        for cf in vault_changed:
            if not allow_shared_summary and (
                cf == "log.md" or cf == "AGENTS.md" or cf.startswith("wiki/mocs/")
            ):
                raise PermissionError(
                    f"partition violation — shared summary file {cf} requires --allow-shared-summary"
                )
            if owned_list and cf not in owned_list:
                raise PermissionError(
                    f"single-writer violation — {cf} outside declared --owns ({owns})"
                )

        wt_path = _find_branch_worktree(repo_root, branch)
        check_repo = wt_path if (wt_path is not None and wt_path.is_dir()) else repo_root

        if not dry_run:
            if wt_path is not None and wt_path.is_dir():
                subprocess.run(["git", "-C", str(wt_path), "rebase", target], check=True, capture_output=True, text=True)
            else:
                subprocess.run(["git", "-C", str(repo_root), "rebase", target, branch], check=True, capture_output=True, text=True)

        check_vault = (check_repo / rel_sub).resolve()
        val_code, rep, _ = v.validate_vault(check_vault)
        if val_code != 0:
            msgs = "; ".join(f"{p}: {m}" for p, m in rep.errors[:5])
            raise RuntimeError(f"validate failed on rebased tree: {msgs}")

        wg_ok, wg_failures = wg.check_ci(check_vault)
        if not wg_ok:
            raise RuntimeError(f"write_gate --ci failed on rebased tree: {'; '.join(wg_failures[:5])}")

        if not dry_run:
            cur_branch = subprocess.run(
                ["git", "-C", str(repo_root), "rev-parse", "--abbrev-ref", "HEAD"],
                capture_output=True,
                text=True,
                check=True,
            ).stdout.strip()
            if cur_branch != target:
                subprocess.run(["git", "-C", str(repo_root), "checkout", target], check=True, capture_output=True, text=True)
            if mode == "ff-only":
                subprocess.run(["git", "-C", str(repo_root), "merge", "--ff-only", branch], check=True, capture_output=True, text=True)
            else:
                subprocess.run(
                    ["git", "-C", str(repo_root), "merge", "--no-ff", "-m", f"chore(merge-queue): integrate {branch}", branch],
                    check=True,
                    capture_output=True,
                    text=True,
                )

        return {
            "branch": branch,
            "target": target,
            "mode": mode,
            "dry_run": dry_run,
            "changed_files": vault_changed,
            "merged": not dry_run,
        }
    finally:
        _release_lock(lock_dir)


def add_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--root", type=Path, default=v.DEFAULT_ROOT)
    parser.add_argument("--branch", required=True, help="Source branch produced by an agent worktree")
    parser.add_argument("--target", default="main", help="Target integration branch (default: main)")
    parser.add_argument("--owns", default="", help="Comma-separated files exclusively owned by this writer")
    parser.add_argument("--writer-id", default="", help="Writer identifier stored in queue lock metadata")
    parser.add_argument("--mode", choices=["ff-only", "no-ff"], default="ff-only")
    parser.add_argument("--wait-seconds", type=int, default=30)
    parser.add_argument("--allow-shared-summary", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--json", action="store_true")


def run(args: argparse.Namespace) -> int:
    try:
        res = run_merge_queue(
            args.root,
            branch=args.branch,
            target=args.target,
            owns=args.owns,
            writer_id=args.writer_id,
            mode=args.mode,
            wait_seconds=args.wait_seconds,
            allow_shared_summary=args.allow_shared_summary,
            dry_run=args.dry_run,
        )
    except (PermissionError, TimeoutError, ValueError, RuntimeError, subprocess.CalledProcessError) as exc:
        detail = exc.stderr.strip() if isinstance(exc, subprocess.CalledProcessError) and exc.stderr else str(exc)
        print(f"merge-queue: {detail}", file=sys.stderr)
        return 1

    if args.json:
        print(json.dumps(res, indent=2))
    else:
        status = "dry-run passed" if res["dry_run"] else f"merged {res['branch']} into {res['target']} ({res['mode']})"
        print(f"merge-queue: {status} ({len(res['changed_files'])} file(s))")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Serialized multi-agent merge queue for engram worktrees."
    )
    add_arguments(parser)
    return run(parser.parse_args(argv))


if __name__ == "__main__":
    raise SystemExit(main())
