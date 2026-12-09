"""Zero-dependency BM25 local search and optional qmd index integration."""

from __future__ import annotations

import argparse
from collections import Counter
import json
import math
from pathlib import Path
import re
import shutil
import subprocess
import sys
from typing import Any

from ._paths import resolve_vault_root, templates_dir
from . import validate as v

TOKEN_RE = re.compile(r"[A-Za-z0-9_.-]{2,}")


def tokenize(text: str) -> list[str]:
    """Extract normalized alphanumeric/identifier terms for lexical search."""
    return [tok.casefold() for tok in TOKEN_RE.findall(text)]


def _iter_indexable_docs(root: Path, dirs: tuple[str, ...] = ("wiki", "research", "_sources")) -> list[Path]:
    docs: list[Path] = []
    for sub in dirs:
        base = root / sub
        if base.is_dir():
            for path in sorted(base.rglob("*.md")):
                if path.is_file():
                    docs.append(path)
    return docs


def bm25_search(
    root: Path,
    query: str,
    limit: int = 10,
    dirs: tuple[str, ...] = ("wiki", "research", "_sources"),
    k1: float = 1.5,
    b: float = 0.75,
) -> list[dict[str, Any]]:
    """Rank vault Markdown documents deterministically using Okapi BM25."""
    q_terms = tokenize(query)
    if not q_terms:
        return []

    corpus: list[dict[str, Any]] = []
    df: Counter[str] = Counter()
    total_len = 0

    for doc in _iter_indexable_docs(root, dirs=dirs):
        raw = doc.read_text(encoding="utf-8-sig")
        rel = "/" + v.relpath(doc, root)
        fm = v.read_frontmatter(doc) or {}
        title = str(fm.get("title") or doc.stem)
        searchable = f"{title}\n{rel}\n{raw}"
        doc_tokens = tokenize(searchable)
        tf = Counter(doc_tokens)
        doc_len = max(1, len(doc_tokens))
        total_len += doc_len
        for tok in tf:
            df[tok] += 1
        corpus.append(
            {
                "path": rel,
                "title": title,
                "text": raw,
                "tf": tf,
                "len": doc_len,
            }
        )

    if not corpus:
        return []

    n_docs = len(corpus)
    avgdl = total_len / n_docs
    scored: list[tuple[float, dict[str, Any]]] = []

    for entry in corpus:
        score = 0.0
        tf = entry["tf"]
        dl = entry["len"]
        for term in q_terms:
            freq = tf.get(term, 0)
            if freq == 0:
                continue
            idf = math.log(1.0 + (n_docs - df[term] + 0.5) / (df[term] + 0.5))
            denom = freq + k1 * (1.0 - b + b * (dl / avgdl))
            score += idf * (freq * (k1 + 1.0)) / max(1e-9, denom)
        if score > 0.0:
            snippet = _best_snippet(entry["text"], q_terms)
            scored.append(
                (
                    score,
                    {
                        "path": entry["path"],
                        "title": entry["title"],
                        "score": round(score, 4),
                        "snippet": snippet,
                        "backend": "bm25-stdlib",
                    },
                )
            )

    scored.sort(key=lambda item: (-item[0], item[1]["path"]))
    return [item[1] for item in scored[:limit]]


def _best_snippet(text: str, q_terms: list[str], max_chars: int = 240) -> str:
    _, body = v.split_frontmatter(text)
    lines = [ln.strip() for ln in body.splitlines() if ln.strip() and not ln.lstrip().startswith("[^")]
    if not lines:
        return ""
    best = max(lines, key=lambda ln: sum(ln.casefold().count(t) for t in q_terms))
    if len(best) > max_chars:
        return best[: max_chars - 3] + "..."
    return best


def run_qmd_search(
    root: Path,
    query: str,
    collection: str = "engram",
    mode: str = "bm25",
    limit: int = 10,
) -> list[dict[str, Any]] | None:
    """Query local qmd CLI when installed; return None if unavailable."""
    qmd_bin = shutil.which("qmd")
    if not qmd_bin:
        return None
    subcmd = "query" if mode == "hybrid" else "search"
    cmd = [qmd_bin, subcmd, query, "-c", collection, "-n", str(limit), "--json"]
    try:
        proc = subprocess.run(cmd, cwd=root, capture_output=True, text=True, check=False, timeout=20)
    except Exception:
        return None
    if proc.returncode != 0 or not proc.stdout.strip():
        return None
    try:
        raw = json.loads(proc.stdout)
    except json.JSONDecodeError:
        return None
    items = raw if isinstance(raw, list) else raw.get("results", [])
    hits: list[dict[str, Any]] = []
    for item in items:
        if not isinstance(item, dict):
            continue
        p = str(item.get("path") or item.get("file") or "")
        if p and not p.startswith("/"):
            p = "/" + p.lstrip("./")
        hits.append(
            {
                "path": p,
                "title": str(item.get("title") or ""),
                "score": float(item.get("score") or 0.0),
                "snippet": str(item.get("snippet") or item.get("text") or ""),
                "backend": f"qmd-{subcmd}",
            }
        )
    return hits


def search_vault(
    root: Path,
    query: str,
    collection: str = "engram",
    mode: str = "bm25",
    limit: int = 10,
    prefer_qmd: bool = True,
) -> dict[str, Any]:
    """Run hybrid/BM25 search with mandatory exact BM25 fallback."""
    hits: list[dict[str, Any]] | None = None
    backend = "bm25-stdlib"
    if prefer_qmd:
        hits = run_qmd_search(root, query, collection=collection, mode=mode, limit=limit)
        if hits:
            backend = hits[0].get("backend", "qmd")
    if not hits:
        hits = bm25_search(root, query, limit=limit)
        backend = "bm25-stdlib"
    return {
        "query": query,
        "mode": mode,
        "backend": backend,
        "count": len(hits),
        "hits": hits,
    }


def index_vault(
    root: Path,
    collection: str = "engram",
    install_hook: bool = False,
    skip_embed: bool = False,
) -> dict[str, Any]:
    """Install optional post-commit hook and refresh qmd/BM25 index metadata."""
    result: dict[str, Any] = {
        "root": str(root),
        "collection": collection,
        "qmd_available": False,
        "hook_installed": False,
    }
    if install_hook:
        tdir = templates_dir()
        hook_src = tdir / "hooks" / "post-commit"
        reindex_src = tdir / "hooks" / "reindex.sh"
        scripts_dir = root / "scripts"
        scripts_dir.mkdir(parents=True, exist_ok=True)
        reindex_dst = scripts_dir / "reindex.sh"
        reindex_dst.write_text(reindex_src.read_text(encoding="utf-8"), encoding="utf-8", newline="\n")
        git_dir = root / ".git"
        if git_dir.is_dir():
            hooks_dir = git_dir / "hooks"
            hooks_dir.mkdir(parents=True, exist_ok=True)
            hook_dst = hooks_dir / "post-commit"
            hook_dst.write_text(hook_src.read_text(encoding="utf-8"), encoding="utf-8", newline="\n")
            try:
                hook_dst.chmod(0o755)
                reindex_dst.chmod(0o755)
            except OSError:
                pass
            result["hook_installed"] = True

    qmd_bin = shutil.which("qmd")
    if qmd_bin:
        result["qmd_available"] = True
        show = subprocess.run(
            [qmd_bin, "collection", "show", collection],
            cwd=root,
            capture_output=True,
            text=True,
            check=False,
        )
        if show.returncode != 0:
            subprocess.run(
                [qmd_bin, "collection", "add", str(root), "--name", collection],
                cwd=root,
                check=False,
            )
        subprocess.run([qmd_bin, "update"], cwd=root, check=False)
        if not skip_embed:
            subprocess.run([qmd_bin, "embed", "-c", collection], cwd=root, check=False)
        result["backend"] = "qmd"
    else:
        docs = _iter_indexable_docs(root)
        result["backend"] = "bm25-stdlib"
        result["indexed_docs"] = len(docs)
    return result


def main_search(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Search an engram vault (qmd or BM25 fallback).")
    parser.add_argument("target_or_query", nargs="?", help="Query text or optional vault path")
    parser.add_argument("extra_query", nargs="?", help="Query text when first arg is vault path")
    parser.add_argument("--root", type=Path, default=None)
    parser.add_argument("--collection", default="engram")
    parser.add_argument("--mode", choices=("bm25", "hybrid"), default="bm25")
    parser.add_argument("--limit", type=int, default=10)
    parser.add_argument("--no-qmd", action="store_true")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)

    if args.extra_query is not None and args.root is None:
        root = resolve_vault_root(args.target_or_query)
        query = args.extra_query
    else:
        root = resolve_vault_root(args.root)
        query = args.target_or_query or ""

    if not query.strip():
        parser.error("query is required")

    res = search_vault(
        root,
        query,
        collection=args.collection,
        mode=args.mode,
        limit=args.limit,
        prefer_qmd=not args.no_qmd,
    )
    if args.json:
        print(json.dumps(res, indent=2))
    else:
        print(f"engram search ({res['backend']}, {res['count']} hit(s)):")
        for hit in res["hits"]:
            print(f"  {hit['path']} (score={hit['score']}): {hit['snippet']}")
    return 0


def main_index(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Refresh local search index and optional post-commit hook.")
    parser.add_argument("path", nargs="?", default=None, help="Vault root directory")
    parser.add_argument("--root", type=Path, default=None)
    parser.add_argument("--collection", default="engram")
    parser.add_argument("--install-hook", action="store_true")
    parser.add_argument("--skip-embed", action="store_true")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)

    root = resolve_vault_root(args.root or args.path)
    res = index_vault(
        root,
        collection=args.collection,
        install_hook=args.install_hook,
        skip_embed=args.skip_embed,
    )
    if args.json:
        print(json.dumps(res, indent=2))
    else:
        print(
            f"engram index: backend={res['backend']} hook_installed={res['hook_installed']} "
            f"docs={res.get('indexed_docs', 'qmd-managed')}"
        )
    return 0
