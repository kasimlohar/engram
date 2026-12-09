#!/bin/sh
# Refresh the disposable qmd index for this bundle.
#
# Git-tracked Markdown is the source of truth. The index and its models live
# outside the repository (or in an ignored local cache), so deleting them is
# always safe.
set -eu

script_dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
repo_root=$(CDPATH= cd -- "$script_dir/.." && pwd)
collection=${QMD_COLLECTION:-engram}

if ! command -v qmd >/dev/null 2>&1; then
    echo "reindex: qmd not found; install it with: npm install -g @tobilu/qmd" >&2
    exit 127
fi

# A fresh clone has no qmd collection yet. Registering it here keeps the hook
# useful without requiring a separate bootstrap step.
if ! qmd collection show "$collection" >/dev/null 2>&1; then
    qmd collection add "$repo_root" --name "$collection"
fi

# qmd update uses the collection's recorded path; cd keeps relative paths stable.
cd "$repo_root/.."
qmd update
qmd embed -c "$collection"
