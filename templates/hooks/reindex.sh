#!/bin/sh
# Refresh disposable Tier 2 (qmd) and Tier 3 (Neo4j) indexes from Markdown truth.
set -eu

script_dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
repo_root=$(CDPATH= cd -- "$script_dir/.." && pwd)
collection=${QMD_COLLECTION:-engram}

if command -v qmd >/dev/null 2>&1; then
    if ! qmd collection show "$collection" >/dev/null 2>&1; then
        qmd collection add "$repo_root" --name "$collection"
    fi
    qmd update
    qmd embed -c "$collection"
fi

if [ "${NEO4J_SKIP_SYNC:-0}" != "1" ] && [ -f "$repo_root/docker-compose.yml" ] && command -v engram >/dev/null 2>&1; then
    engram sync-graph "$repo_root"
fi
