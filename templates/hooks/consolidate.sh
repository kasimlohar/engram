#!/bin/sh
# Run offline lint, entity resolution, and validation inside an isolated Git worktree.
set -eu

mode="lint"
branch=""
root_dir=$(pwd)

while [ "$#" -gt 0 ]; do
    case "$1" in
        --root) root_dir="$2"; shift 2 ;;
        --mode) mode="$2"; shift 2 ;;
        --branch) branch="$2"; shift 2 ;;
        *) shift ;;
    esac
done

ts=$(date -u +"%Y%m%dT%H%M%SZ")
branch=${branch:-"consolidate/${mode}-${ts}"}
wt_dir="$root_dir/.worktrees/$(printf '%s' "$branch" | tr '/:' '--')"
mkdir -p "$root_dir/.worktrees"
git -C "$root_dir" worktree add -b "$branch" "$wt_dir" HEAD >/dev/null
engram resolve --root "$wt_dir" scan
engram validate --root "$wt_dir"
echo "Worktree staged at $wt_dir (branch $branch). Review diff before merging."
