#!/bin/sh
# Serialized Multi-Agent Merge Queue for engram worktrees.
set -eu

branch=""
target="main"
owns=""
mode="ff-only"
allow_shared=0

while [ "$#" -gt 0 ]; do
    case "$1" in
        --branch) branch="$2"; shift 2 ;;
        --target) target="$2"; shift 2 ;;
        --owns) owns="$2"; shift 2 ;;
        --mode) mode="$2"; shift 2 ;;
        --allow-shared-summary) allow_shared=1; shift ;;
        *) echo "merge_queue: unknown option: $1" >&2; exit 2 ;;
    esac
done

[ -n "$branch" ] || { echo "merge_queue: --branch is required" >&2; exit 2; }
repo_root=$(git rev-parse --show-toplevel)
lock_dir="$repo_root/.git/engram-merge-queue.lock.d"
while ! mkdir "$lock_dir" 2>/dev/null; do sleep 1; done
trap 'rm -rf "$lock_dir"' EXIT

for cf in $(git -C "$repo_root" diff --name-only "$target..$branch"); do
    if [ "$allow_shared" -eq 0 ]; then
        case "$cf" in log.md|wiki/mocs/*|AGENTS.md)
            echo "merge_queue: shared summary $cf requires --allow-shared-summary" >&2; exit 1 ;;
        esac
    fi
    if [ -n "$owns" ] && ! printf '%s' ",$owns," | tr ',' '\n' | grep -Fxq "${cf#/}"; then
        echo "merge_queue: $cf outside --owns ($owns)" >&2; exit 1
    fi
done

git -C "$repo_root" rebase "$target" "$branch"
engram validate --root "$repo_root"
git -C "$repo_root" checkout "$target"
if [ "$mode" = "ff-only" ]; then
    git -C "$repo_root" merge --ff-only "$branch"
else
    git -C "$repo_root" merge --no-ff -m "chore(merge-queue): integrate $branch" "$branch"
fi
