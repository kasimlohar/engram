#!/usr/bin/env python3
"""Evidence-Anchored Offline Consolidation ("Dreaming") for engram.

Executes inside an isolated Git worktree and optionally opens a PR for human review:
1. Injects active consolidation constraints from _errors/error_book.yaml.
2. Audits canonical wiki/ pages strictly against _sources/, transcripts, and .claims/ hashes.
3. Detects (and optionally deterministically repairs) broken links, missing hub coverage,
   and entity duplicate candidates via Tier 3 graph analytics.
4. Enforces anti-Mapmaker size budgets (per-page bytes/lines, per-dir file counts,
   and total wiki/ vs _sources/ byte ratio).
5. Logs telemetry to metrics.jsonl and optionally records Error Book progress.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from error_book import (
    active_constraints,
    discover_error,
    format_injected_prompt,
    verify_and_close,
)
from metrics import log_metric
import resolve as res_mod
import validate as v


def _find_broken_links(root: Path, docs: list[Path]) -> list[dict[str, Any]]:
    broken: list[dict[str, Any]] = []
    for doc in docs:
        rel = v.relpath(doc, root)
        text = doc.read_text(encoding="utf-8-sig")
        for match in v.LINK_RE.finditer(v.strip_code(text)):
            dest = match.group(1).strip()
            if dest.startswith("<") and dest.endswith(">"):
                dest = dest[1:-1].strip()
            if (
                not dest
                or dest.startswith("#")
                or dest.startswith("//")
                or v.SCHEME_RE.match(dest)
                or not dest.startswith("/")
            ):
                continue
            target, err = v.resolve_bundle_path(root, dest)
            if err is not None or target is None or not target.exists():
                broken.append({"source_doc": f"/{rel}", "broken_target": dest})
    return broken


def _suggest_link_target(root: Path, broken_target: str, canonical_pages: list[Path]) -> str | None:
    """Return unique candidate /wiki/... target when basename or normalized stem matches."""
    target_stem = Path(broken_target.split("#", 1)[0]).stem
    norm_target = v.NORMALIZE_RE.sub("", target_stem.casefold())
    if not norm_target:
        return None
    exact_stem = []
    fuzzy_suffix = []
    for page in canonical_pages:
        page_rel = "/" + v.relpath(page, root)
        page_norm = v.NORMALIZE_RE.sub("", page.stem.casefold())
        if page_norm == norm_target:
            exact_stem.append(page_rel)
        elif norm_target in page_norm or page_norm in norm_target:
            fuzzy_suffix.append(page_rel)
    if len(exact_stem) == 1:
        return exact_stem[0]
    if not exact_stem and len(fuzzy_suffix) == 1:
        return fuzzy_suffix[0]
    return None


def _repair_broken_links(root: Path, broken: list[dict[str, Any]], canonical_pages: list[Path]) -> list[dict[str, str]]:
    repairs: list[dict[str, str]] = []
    by_doc: dict[str, list[dict[str, Any]]] = {}
    for item in broken:
        by_doc.setdefault(item["source_doc"], []).append(item)

    for doc_rel, items in by_doc.items():
        doc_path, err = v.resolve_bundle_path(root, doc_rel)
        if err or doc_path is None or not doc_path.is_file():
            continue
        text = doc_path.read_text(encoding="utf-8-sig")
        new_text = text
        for item in items:
            candidate = _suggest_link_target(root, item["broken_target"], canonical_pages)
            if candidate and item["broken_target"] in new_text:
                new_text = new_text.replace(f"({item['broken_target']})", f"({candidate})")
                repairs.append({"doc": doc_rel, "from": item["broken_target"], "to": candidate})
        if new_text != text:
            doc_path.write_text(new_text, encoding="utf-8", newline="\n")
    return repairs


def _check_missing_hubs(root: Path, nodes: list[Path], link_docs: list[Path]) -> dict[str, Any]:
    incoming = v.collect_incoming(root, nodes, link_docs)
    orphans = [f"/{v.relpath(p, root)}" for p, cnt in incoming.items() if cnt == 0]
    mocs_dir = root / "wiki" / "mocs"
    moc_targets: set[str] = set()
    if mocs_dir.is_dir():
        for moc in sorted(mocs_dir.glob("*.md")):
            text = moc.read_text(encoding="utf-8-sig")
            for match in v.LINK_RE.finditer(v.strip_code(text)):
                dest = match.group(1).strip()
                if dest.startswith("/wiki/"):
                    moc_targets.add(dest.split("#", 1)[0])

    unindexed_non_mocs: list[str] = []
    missing_dir_hubs: list[str] = []
    wiki_root = root / "wiki"
    if wiki_root.is_dir():
        for subdir in sorted(p for p in wiki_root.iterdir() if p.is_dir() and p.name != "mocs"):
            pages = [p for p in subdir.glob("*.md") if p.is_file()]
            covered = [p for p in pages if ("/" + v.relpath(p, root)) in moc_targets]
            if len(pages) >= 3 and not covered:
                missing_dir_hubs.append(f"/wiki/{subdir.name}/")
            for p in pages:
                rel = "/" + v.relpath(p, root)
                if rel not in moc_targets:
                    unindexed_non_mocs.append(rel)

    return {
        "orphan_pages": sorted(orphans),
        "missing_dir_hubs": sorted(missing_dir_hubs),
        "unindexed_by_moc": sorted(unindexed_non_mocs),
    }


def _check_mapmaker_budgets(
    root: Path,
    max_page_bytes: int,
    max_page_lines: int,
    max_dir_files: int,
    max_wiki_source_ratio: float,
) -> dict[str, Any]:
    wiki_dir = root / "wiki"
    sources_dir = root / "_sources"
    wiki_files = sorted(p for p in wiki_dir.rglob("*.md") if p.is_file()) if wiki_dir.is_dir() else []
    source_files = (
        sorted(p for p in sources_dir.rglob("*") if p.is_file() and ".ingress" not in p.parts)
        if sources_dir.is_dir()
        else []
    )
    wiki_bytes = sum(p.stat().st_size for p in wiki_files)
    source_bytes = sum(p.stat().st_size for p in source_files)
    ratio = round(wiki_bytes / source_bytes, 4) if source_bytes > 0 else 0.0

    bloated_pages: list[dict[str, Any]] = []
    stub_pages: list[str] = []
    dir_counts: dict[str, int] = {}

    for page in wiki_files:
        rel = "/" + v.relpath(page, root)
        raw = page.read_bytes()
        lines = raw.decode("utf-8-sig", errors="replace").splitlines()
        size_b = len(raw)
        line_cnt = len(lines)
        parent_rel = "/" + v.relpath(page.parent, root)
        dir_counts[parent_rel] = dir_counts.get(parent_rel, 0) + 1

        if size_b > max_page_bytes or line_cnt > max_page_lines:
            h2_headings = [ln.strip() for ln in lines if ln.startswith("## ")]
            bloated_pages.append(
                {
                    "path": rel,
                    "bytes": size_b,
                    "lines": line_cnt,
                    "split_candidates": h2_headings,
                }
            )
        if size_b < 250 and page.parent.name != "mocs":
            stub_pages.append(rel)

    sprawling_dirs = [
        {"dir": d, "file_count": cnt, "limit": max_dir_files}
        for d, cnt in sorted(dir_counts.items())
        if cnt > max_dir_files
    ]

    return {
        "wiki_bytes": wiki_bytes,
        "source_bytes": source_bytes,
        "wiki_to_source_ratio": ratio,
        "max_wiki_source_ratio": max_wiki_source_ratio,
        "ratio_exceeded": source_bytes > 0 and ratio > max_wiki_source_ratio,
        "bloated_pages": bloated_pages,
        "sprawling_dirs": sprawling_dirs,
        "defragment_stubs": sorted(stub_pages) if len(stub_pages) > 5 else [],
    }


def _create_worktree(repo_root: Path, branch: str) -> Path:
    slug = re.sub(r"[^a-zA-Z0-9._-]+", "-", branch)
    wt_dir = repo_root / ".worktrees" / slug
    wt_dir.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        ["git", "-C", str(repo_root), "worktree", "add", "-b", branch, str(wt_dir), "HEAD"],
        check=True,
        capture_output=True,
        text=True,
    )
    return wt_dir


def _cleanup_worktree(repo_root: Path, wt_dir: Path, branch: str) -> None:
    subprocess.run(
        ["git", "-C", str(repo_root), "worktree", "remove", "--force", str(wt_dir)],
        capture_output=True,
        text=True,
    )
    subprocess.run(
        ["git", "-C", str(repo_root), "branch", "-D", branch],
        capture_output=True,
        text=True,
    )


def run_dream_pass(
    root: Path,
    *,
    use_worktree: bool = True,
    keep_worktree: bool = False,
    repair: bool = False,
    max_page_bytes: int = 12288,
    max_page_lines: int = 250,
    max_dir_files: int = 25,
    max_wiki_source_ratio: float = 1.2,
    transcripts_dir: Path | None = None,
    update_error_book: bool = False,
    open_pr: bool = False,
    tokens: int = 0,
    cost_usd: float = 0.0,
) -> dict[str, Any]:
    t0 = time.perf_counter()
    ts_slug = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    branch = f"dream/consolidate-{ts_slug}"
    wt_dir = _create_worktree(root, branch) if use_worktree else root
    work_root = wt_dir.resolve()

    injected = active_constraints(root, scope="consolidation")
    injected_banner = format_injected_prompt(injected, "consolidation")

    nodes = list(v.iter_nodes(work_root))
    link_docs = list(v.iter_link_docs(work_root))
    canonical_pages = v.wiki_page_set(work_root, nodes)

    broken_links = _find_broken_links(work_root, link_docs)
    repairs: list[dict[str, str]] = []
    if repair and broken_links:
        repairs = _repair_broken_links(work_root, broken_links, canonical_pages)
        broken_links = _find_broken_links(work_root, link_docs)

    report = v.Report()
    v.validate_claims(work_root, nodes, report)
    stale_claim_errors = [
        {"path": p, "message": m}
        for p, m in report.errors
        if m.startswith(("STALE:", "CLAIMS DISCIPLINE:"))
    ]

    transcript_count = 0
    if transcripts_dir and transcripts_dir.is_dir():
        transcript_count = sum(1 for p in transcripts_dir.rglob("*") if p.is_file())

    hub_audit = _check_missing_hubs(work_root, nodes, link_docs)
    budgets = _check_mapmaker_budgets(
        work_root,
        max_page_bytes=max_page_bytes,
        max_page_lines=max_page_lines,
        max_dir_files=max_dir_files,
        max_wiki_source_ratio=max_wiki_source_ratio,
    )

    # Graph-assisted duplicate scan using Tier 3 analytics over the worktree graph.
    dup_candidates = res_mod.score_candidates(work_root, use_neo4j=False)
    high_or_med_dups = [
        {"pair": [d["a"], d["b"]], "band": d["band"], "score": d["score"]}
        for d in dup_candidates
        if d.get("action") in ("MERGE_CANDIDATE", "PROPOSE_SAME_AS")
    ]

    # Record deterministic failures in Error Book on host root when requested.
    failed_causes: set[str] = set()
    if broken_links:
        failed_causes.add("broken_bundle_link")
    if stale_claim_errors:
        failed_causes.add("claim_span_drift")
    if budgets["ratio_exceeded"] or budgets["bloated_pages"] or budgets["sprawling_dirs"]:
        failed_causes.add("mapmaker_size_budget")

    if update_error_book:
        if broken_links:
            discover_error(
                root,
                "deterministic",
                "broken_bundle_link",
                f"Dream audit found {len(broken_links)} broken bundle-relative link(s)",
                scope="consolidation",
                evidence=broken_links[0]["broken_target"],
            )
        if stale_claim_errors:
            discover_error(
                root,
                "deterministic",
                "claim_span_drift",
                f"Dream audit found {len(stale_claim_errors)} stale/mismatched .claims/ entry(s)",
                scope="consolidation",
                evidence=stale_claim_errors[0]["path"],
            )
        if budgets["ratio_exceeded"] or budgets["bloated_pages"] or budgets["sprawling_dirs"]:
            discover_error(
                root,
                "deterministic",
                "mapmaker_size_budget",
                "Dream audit flagged Mapmaker size budget exceedance",
                scope="consolidation",
                evidence=(budgets["bloated_pages"][0]["path"] if budgets["bloated_pages"] else "wiki/ratio"),
            )
        verify_and_close(root, scope="consolidation", failed_causes=failed_causes)

    worktree_dirty = False
    pr_url: str | None = None
    if use_worktree:
        status_proc = subprocess.run(
            ["git", "-C", str(work_root), "status", "--porcelain"],
            capture_output=True,
            text=True,
        )
        worktree_dirty = bool(status_proc.stdout.strip())
        if worktree_dirty and open_pr:
            subprocess.run(["git", "-C", str(work_root), "add", "-A"], check=True)
            msg = (
                f"chore(dream): offline consolidation repair ({ts_slug})\n\n"
                "Co-Authored-By: Claude Code <noreply@anthropic.com>"
            )
            subprocess.run(["git", "-C", str(work_root), "commit", "-m", msg], check=True)
            subprocess.run(["git", "-C", str(work_root), "push", "-u", "origin", branch], check=True)
            pr_proc = subprocess.run(
                [
                    "gh",
                    "pr",
                    "create",
                    "--title",
                    f"Dream consolidation ({ts_slug})",
                    "--body",
                    f"Automated evidence-anchored dream pass.\n\nRepairs applied: {len(repairs)}",
                    "--base",
                    "main",
                    "--head",
                    branch,
                ],
                cwd=str(work_root),
                capture_output=True,
                text=True,
            )
            if pr_proc.returncode == 0:
                pr_url = pr_proc.stdout.strip()
        if not worktree_dirty and not keep_worktree:
            _cleanup_worktree(root, work_root, branch)

    duration_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    log_metric(
        root,
        "dream_consolidation",
        duration_ms=duration_ms,
        tokens=tokens,
        cost_usd=cost_usd,
        worktree=use_worktree,
        broken_links=len(broken_links),
        repairs_applied=len(repairs),
        stale_claims=len(stale_claim_errors),
        bloated_pages=len(budgets["bloated_pages"]),
        sprawling_dirs=len(budgets["sprawling_dirs"]),
        wiki_to_source_ratio=budgets["wiki_to_source_ratio"],
        duplicate_candidates=len(high_or_med_dups),
        missing_hubs=len(hub_audit["orphan_pages"]) + len(hub_audit["missing_dir_hubs"]),
    )

    return {
        "worktree": str(work_root) if use_worktree and (keep_worktree or worktree_dirty) else None,
        "branch": branch if use_worktree else None,
        "duration_ms": duration_ms,
        "injected_constraints": [c["id"] for c in injected],
        "injected_prompt_block": injected_banner,
        "transcripts_scanned": transcript_count,
        "broken_links": broken_links,
        "repairs_applied": repairs,
        "stale_claim_errors": stale_claim_errors,
        "hub_audit": hub_audit,
        "size_budgets": budgets,
        "duplicate_candidates": high_or_med_dups,
        "pr_url": pr_url,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Evidence-anchored offline dreaming pass in an isolated Git worktree."
    )
    parser.add_argument("--root", type=Path, default=v.DEFAULT_ROOT)
    parser.add_argument("--no-worktree", action="store_true", help="Audit root directly instead of spawning a worktree")
    parser.add_argument("--keep-worktree", action="store_true")
    parser.add_argument("--repair", action="store_true", help="Apply deterministic dead-link repairs in worktree")
    parser.add_argument("--open-pr", action="store_true", help="Commit repaired worktree branch and open human review PR")
    parser.add_argument("--max-page-bytes", type=int, default=12288)
    parser.add_argument("--max-page-lines", type=int, default=250)
    parser.add_argument("--max-dir-files", type=int, default=25)
    parser.add_argument("--max-wiki-source-ratio", type=float, default=1.2)
    parser.add_argument("--transcripts", type=Path, default=None)
    parser.add_argument("--update-error-book", action="store_true")
    parser.add_argument("--tokens", type=int, default=0)
    parser.add_argument("--cost-usd", type=float, default=0.0)
    parser.add_argument("--fail-on-findings", action="store_true", help="Exit 1 if any audit violation remains")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)

    root = args.root.resolve()
    result = run_dream_pass(
        root,
        use_worktree=not args.no_worktree,
        keep_worktree=args.keep_worktree,
        repair=args.repair,
        max_page_bytes=args.max_page_bytes,
        max_page_lines=args.max_page_lines,
        max_dir_files=args.max_dir_files,
        max_wiki_source_ratio=args.max_wiki_source_ratio,
        transcripts_dir=args.transcripts.resolve() if args.transcripts else None,
        update_error_book=args.update_error_book,
        open_pr=args.open_pr,
        tokens=args.tokens,
        cost_usd=args.cost_usd,
    )

    if args.json:
        print(json.dumps(result, indent=2))
    else:
        budgets = result["size_budgets"]
        print(
            f"dream: duration={result['duration_ms']}ms broken_links={len(result['broken_links'])} "
            f"repairs={len(result['repairs_applied'])} stale_claims={len(result['stale_claim_errors'])} "
            f"bloated_pages={len(budgets['bloated_pages'])} ratio={budgets['wiki_to_source_ratio']} "
            f"(limit {budgets['max_wiki_source_ratio']}) dups={len(result['duplicate_candidates'])}"
        )
        if result["injected_prompt_block"]:
            print(result["injected_prompt_block"])

    has_findings = bool(
        result["broken_links"]
        or result["stale_claim_errors"]
        or result["size_budgets"]["ratio_exceeded"]
        or result["size_budgets"]["bloated_pages"]
        or result["size_budgets"]["sprawling_dirs"]
        or result["hub_audit"]["missing_dir_hubs"]
    )
    if args.fail_on_findings and has_findings:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())