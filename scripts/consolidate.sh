#!/bin/sh
# Run offline lint, staleness checks, or entity resolution inside an isolated
# Git worktree with single-writer file partitioning.
#
# Never edits main directly; validates changes inside the worktree before
# proposing a merge to main.
set -eu

script_dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
repo_root=$(CDPATH= cd -- "$script_dir/.." && pwd)

mode="lint"
branch=""
owns=""
writer_id="${USER:-${USERNAME:-agent}}"
keep_worktree=0
exec_cmd=""

usage() {
    cat <<'EOF'
Usage: consolidate.sh [options]
  --mode <lint|resolve|repair>   Consolidation pass type (default: lint)
  --branch <name>                Target worktree branch (default: consolidate/<ts>)
  --owns <p1,p2,...>             Comma-separated entity file paths owned by this writer
  --writer-id <id>               Writer identifier for partition lock metadata
  --exec <shell-cmd>             Optional command to execute inside the isolated worktree
  --keep-worktree                Keep the worktree directory after completion
EOF
}

while [ "$#" -gt 0 ]; do
    case "$1" in
        --mode) mode="$2"; shift 2 ;;
        --branch) branch="$2"; shift 2 ;;
        --owns) owns="$2"; shift 2 ;;
        --writer-id) writer_id="$2"; shift 2 ;;
        --exec) exec_cmd="$2"; shift 2 ;;
        --keep-worktree) keep_worktree=1; shift ;;
        -h|--help) usage; exit 0 ;;
        *) echo "consolidate: unknown option: $1" >&2; usage >&2; exit 2 ;;
    esac
done

case "$mode" in
    lint|resolve|repair) ;;
    *) echo "consolidate: invalid --mode: $mode" >&2; exit 2 ;;
esac

py_bin=""
if command -v python3 >/dev/null 2>&1 && python3 -c "import sys" >/dev/null 2>&1; then
    py_bin="python3"
elif command -v python >/dev/null 2>&1 && python -c "import sys" >/dev/null 2>&1; then
    py_bin="python"
else
    echo "consolidate: python not found" >&2
    exit 127
fi

ts=$(date -u +"%Y%m%dT%H%M%SZ")
if [ -z "$branch" ]; then
    branch="consolidate/${mode}-${ts}"
fi
slug=$(printf '%s' "$branch" | tr '/:' '--')
worktree_dir="$repo_root/.worktrees/$slug"
lock_dir="$repo_root/.git/engram-partitions"
lock_file="$lock_dir/${slug}.lock"

mkdir -p "$repo_root/.worktrees" "$lock_dir"

# Enforce single-writer partitioning across active consolidation worktrees.
if [ -n "$owns" ]; then
    old_ifs=$IFS
    IFS=','
    for owned in $owns; do
        norm_owned=$(printf '%s' "$owned" | sed 's#^/##')
        case "$norm_owned" in
            log.md|wiki/mocs/*)
                echo "consolidate: concurrency rule forbids parallel edits to shared summary table: $norm_owned" >&2
                exit 2
                ;;
        esac
        for existing_lock in "$lock_dir"/*.lock; do
            [ -f "$existing_lock" ] || continue
            if grep -Fxq "$norm_owned" "$existing_lock"; then
                echo "consolidate: partition conflict on $norm_owned (claimed by $existing_lock)" >&2
                exit 1
            fi
        done
    done
    IFS=$old_ifs
fi

cleanup() {
    rm -f "$lock_file"
    if [ "$keep_worktree" -eq 0 ] && [ -d "$worktree_dir" ]; then
        dirty=$(git -C "$worktree_dir" status --porcelain 2>/dev/null || true)
        ahead=$(git -C "$repo_root" rev-list --count "HEAD..$branch" 2>/dev/null || echo 0)
        if [ -z "$dirty" ] && [ "$ahead" -eq 0 ]; then
            git -C "$repo_root" worktree remove --force "$worktree_dir" >/dev/null 2>&1 || true
            git -C "$repo_root" branch -D "$branch" >/dev/null 2>&1 || true
        fi
    fi
}
trap cleanup EXIT

if [ -n "$owns" ]; then
    printf '%s\n' "$owns" | tr ',' '\n' | sed 's#^/##' > "$lock_file"
else
    printf '# writer=%s mode=%s\n' "$writer_id" "$mode" > "$lock_file"
fi

echo "consolidate: creating isolated worktree $worktree_dir on branch $branch"
git -C "$repo_root" worktree add -b "$branch" "$worktree_dir" HEAD >/dev/null

echo "consolidate: running pre-consolidation validation in worktree"
"$py_bin" "$worktree_dir/scripts/validate.py" --root "$worktree_dir" || true

echo "consolidate: running entity resolution scan in worktree"
"$py_bin" "$worktree_dir/scripts/resolve.py" --root "$worktree_dir" scan

if [ -n "$exec_cmd" ]; then
    echo "consolidate: executing scoped command in worktree"
    (cd "$worktree_dir" && sh -c "$exec_cmd")
fi

# Verify single-writer partition boundaries if --owns was declared.
changed_files=$(git -C "$worktree_dir" status --porcelain | awk '{print $NF}')
if [ -n "$owns" ] && [ -n "$changed_files" ]; then
    for cf in $changed_files; do
        allowed=0
        old_ifs=$IFS
        IFS=','
        for owned in $owns; do
            norm_owned=$(printf '%s' "$owned" | sed 's#^/##')
            if [ "$cf" = "$norm_owned" ]; then
                allowed=1
                break
            fi
        done
        IFS=$old_ifs
        if [ "$allowed" -eq 0 ]; then
            echo "consolidate: partition violation — modified $cf outside --owns ($owns)" >&2
            exit 1
        fi
    done
fi

echo "consolidate: running final validate.py gate in worktree"
"$py_bin" "$worktree_dir/scripts/validate.py" --root "$worktree_dir"

if [ -n "$changed_files" ]; then
    echo "consolidate: changes staged in isolated worktree $worktree_dir (branch $branch)."
    echo "consolidate: review diff and merge manually after approval:"
    echo "  git -C \"$worktree_dir\" diff"
    echo "  git merge --no-ff \"$branch\""
else
    echo "consolidate: no file changes produced; worktree clean."
fi
