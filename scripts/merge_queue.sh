#!/bin/sh
# Serialized Multi-Agent Merge Queue for engram worktrees.
#
# Executes atomically under a filesystem mutex:
#   acquire lock -> verify single-writer partition -> rebase branch on target ->
#   run validate.py + write_gate.py --ci -> fast-forward/merge -> release lock.
set -eu

script_dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
repo_root=$(CDPATH= cd -- "$script_dir/.." && pwd)

branch=""
target="main"
owns=""
writer_id="${USER:-${USERNAME:-agent}}"
mode="ff-only"
wait_seconds=30
allow_shared_summary=0
dry_run=0

usage() {
    cat <<'EOF'
Usage: merge_queue.sh --branch <worktree-branch> [options]
  --branch <name>         Source branch produced by an agent worktree (required)
  --target <name>         Target integration branch (default: main)
  --owns <p1,p2,...>      Comma-separated files exclusively owned by this writer
  --writer-id <id>        Writer identifier stored in queue lock metadata
  --mode <ff-only|no-ff>  Merge strategy after rebase (default: ff-only)
  --wait-seconds <n>      Max seconds to wait for queue lock (default: 30)
  --allow-shared-summary  Permit explicitly serialized updates to log.md/wiki/mocs/AGENTS.md
  --dry-run               Run partition, rebase simulation, and gates without mutating target
EOF
}

while [ "$#" -gt 0 ]; do
    case "$1" in
        --branch) branch="$2"; shift 2 ;;
        --target) target="$2"; shift 2 ;;
        --owns) owns="$2"; shift 2 ;;
        --writer-id) writer_id="$2"; shift 2 ;;
        --mode) mode="$2"; shift 2 ;;
        --wait-seconds) wait_seconds="$2"; shift 2 ;;
        --allow-shared-summary) allow_shared_summary=1; shift ;;
        --dry-run) dry_run=1; shift ;;
        -h|--help) usage; exit 0 ;;
        *) echo "merge_queue: unknown option: $1" >&2; usage >&2; exit 2 ;;
    esac
done

if [ -z "$branch" ]; then
    echo "merge_queue: --branch is required" >&2
    usage >&2
    exit 2
fi

case "$mode" in
    ff-only|no-ff) ;;
    *) echo "merge_queue: invalid --mode: $mode" >&2; exit 2 ;;
esac

py_bin=""
if command -v python3 >/dev/null 2>&1 && python3 -c "import sys" >/dev/null 2>&1; then
    py_bin="python3"
elif command -v python >/dev/null 2>&1 && python -c "import sys" >/dev/null 2>&1; then
    py_bin="python"
else
    echo "merge_queue: python not found" >&2
    exit 127
fi

lock_dir="$repo_root/.git/engram-merge-queue.lock.d"
part_dir="$repo_root/.git/engram-partitions"
mkdir -p "$part_dir"

acquired=0
elapsed=0
while ! mkdir "$lock_dir" 2>/dev/null; do
    if [ "$elapsed" -ge "$wait_seconds" ]; then
        echo "merge_queue: timed out waiting for lock $lock_dir after ${wait_seconds}s" >&2
        exit 1
    fi
    sleep 1
    elapsed=$((elapsed + 1))
done
acquired=1

cleanup() {
    if [ "$acquired" -eq 1 ] && [ -d "$lock_dir" ]; then
        rm -rf "$lock_dir"
    fi
}
trap cleanup EXIT

printf 'writer=%s\nbranch=%s\ntarget=%s\npid=%s\n' "$writer_id" "$branch" "$target" "$$" > "$lock_dir/owner.info"
echo "merge_queue: acquired lock ($lock_dir) for $branch -> $target"

changed_files=$(git -C "$repo_root" diff --name-only "$target..$branch")
if [ -n "$changed_files" ]; then
    for cf in $changed_files; do
        if [ "$allow_shared_summary" -eq 0 ]; then
            case "$cf" in
                log.md|wiki/mocs/*|AGENTS.md)
                    echo "merge_queue: partition violation — shared summary file $cf requires --allow-shared-summary" >&2
                    exit 1
                    ;;
            esac
        fi
        if [ -n "$owns" ]; then
            in_owns=0
            old_ifs=$IFS
            IFS=','
            for owned in $owns; do
                norm_owned=$(printf '%s' "$owned" | sed 's#^/##')
                if [ "$cf" = "$norm_owned" ]; then
                    in_owns=1
                    break
                fi
            done
            IFS=$old_ifs
            if [ "$in_owns" -eq 0 ]; then
                echo "merge_queue: single-writer violation — $cf outside declared --owns ($owns)" >&2
                exit 1
            fi
        fi
    done
fi

worktree_path=$(git -C "$repo_root" worktree list --porcelain | awk -v br="refs/heads/$branch" '
    /^worktree / { wt=$2 }
    /^branch / { if ($2 == br) print wt }
')

check_root="$repo_root"
if [ "$dry_run" -eq 0 ]; then
    if [ -n "$worktree_path" ] && [ -d "$worktree_path" ]; then
        echo "merge_queue: rebasing worktree $worktree_path ($branch) onto $target"
        git -C "$worktree_path" rebase "$target"
        check_root="$worktree_path"
    else
        echo "merge_queue: rebasing branch $branch onto $target"
        git -C "$repo_root" rebase "$target" "$branch"
    fi
else
    echo "merge_queue: dry-run skipping git rebase/merge mutation"
    if [ -n "$worktree_path" ] && [ -d "$worktree_path" ]; then
        check_root="$worktree_path"
    fi
fi

echo "merge_queue: running validate.py + write_gate.py --ci on rebased tree ($check_root)"
"$py_bin" "$check_root/scripts/validate.py" --root "$check_root"
"$py_bin" "$check_root/scripts/write_gate.py" --root "$check_root" --ci

if [ "$dry_run" -eq 0 ]; then
    current_branch=$(git -C "$repo_root" rev-parse --abbrev-ref HEAD)
    if [ "$current_branch" != "$target" ]; then
        git -C "$repo_root" checkout "$target"
    fi
    if [ "$mode" = "ff-only" ]; then
        git -C "$repo_root" merge --ff-only "$branch"
    else
        git -C "$repo_root" merge --no-ff -m "chore(merge-queue): integrate $branch" "$branch"
    fi
    echo "merge_queue: merged $branch into $target ($mode) and releasing lock"
else
    echo "merge_queue: dry-run complete (gates passed); releasing lock"
fi
