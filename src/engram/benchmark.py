"""Continuous No-Wiki Control Benchmark for engram."""

from __future__ import annotations

import argparse
from collections import Counter
import json
import math
from pathlib import Path
import re
import sys
import time
from typing import Any

from . import resolve as res_mod
from . import validate as v
from .egress import _estimate_tokens, egress_search
from .metrics import log_metric

TOKEN_RE = re.compile(r"[A-Za-z0-9_.-]{2,}")
NUM_NORM_RE = re.compile(r"[-–—]")
EVAL_STOPWORDS = {
    "the", "and", "for", "with", "from", "into", "over", "that", "this", "what",
    "when", "where", "which", "who", "how", "did", "does", "was", "were", "are",
    "can", "many", "much", "per", "not", "all", "its", "their", "against",
}
BASELINE_CHOICES = ("all", "grep", "decomp-rag", "engram")


def _norm_text(s: str) -> str:
    return NUM_NORM_RE.sub("-", s.casefold())


def _tokenize(text: str) -> list[str]:
    return [
        t.casefold()
        for t in TOKEN_RE.findall(text)
        if t.casefold() not in EVAL_STOPWORDS
    ]


def _load_source_chunks(root: Path, max_chunk_chars: int = 900) -> list[dict[str, Any]]:
    sources_dir = root / "_sources"
    chunks: list[dict[str, Any]] = []
    if not sources_dir.is_dir():
        return chunks
    for src in sorted(sources_dir.glob("*.md")):
        if not src.is_file():
            continue
        rel = "/" + v.relpath(src, root)
        raw = src.read_text(encoding="utf-8-sig")
        paragraphs = re.split(r"\n{2,}", raw)
        buf = ""
        for para in paragraphs:
            if len(buf) + len(para) + 2 > max_chunk_chars and buf:
                chunks.append({"resource": rel, "text": buf, "tokens": Counter(_tokenize(buf))})
                buf = para
            else:
                buf = f"{buf}\n\n{para}" if buf else para
        if buf:
            chunks.append({"resource": rel, "text": buf, "tokens": Counter(_tokenize(buf))})
    return chunks


def _run_plain_grep(root: Path, query: str, chunks: list[dict[str, Any]], top_k: int = 4) -> dict[str, Any]:
    _ = root
    t0 = time.perf_counter()
    terms = [t for t in _tokenize(query) if len(t) >= 3]
    scored: list[tuple[int, dict[str, Any]]] = []
    for ch in chunks:
        low = ch["text"].casefold()
        hits = sum(low.count(term) for term in terms)
        if hits > 0:
            scored.append((hits, ch))
    scored.sort(key=lambda pair: (-pair[0], pair[1]["resource"]))
    top = [c for _, c in scored[:top_k]]
    context = "\n---\n".join(f"[{c['resource']}]\n{c['text']}" for c in top)
    latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    return {
        "context": context,
        "latency_ms": latency_ms,
        "tokens": _estimate_tokens(context),
        "cited_sources": sorted({c["resource"] for c in top}),
        "verified_claims": 0,
        "total_claims_checked": len(top) or 1,
    }


def _decompose_query(query: str) -> list[str]:
    terms = _tokenize(query)
    if len(terms) <= 4:
        return [query]
    mid = len(terms) // 2
    sub1 = " ".join(terms[: mid + 1])
    sub2 = " ".join(terms[mid - 1 :])
    return [query, sub1, sub2]


def _run_decomp_rag(root: Path, query: str, chunks: list[dict[str, Any]], top_k: int = 5) -> dict[str, Any]:
    _ = root
    t0 = time.perf_counter()
    subqueries = _decompose_query(query)
    n_docs = max(1, len(chunks))
    df: Counter[str] = Counter()
    for ch in chunks:
        for tok in ch["tokens"]:
            df[tok] += 1

    agg_scores: list[tuple[float, dict[str, Any]]] = []
    for ch in chunks:
        score = 0.0
        for sq in subqueries:
            sq_toks = _tokenize(sq)
            for tok in sq_toks:
                tf = ch["tokens"].get(tok, 0)
                if tf:
                    idf = math.log((n_docs + 1) / (1 + df.get(tok, 0))) + 1.0
                    score += (1.0 + math.log(tf)) * idf
        if score > 0:
            agg_scores.append((score, ch))

    agg_scores.sort(key=lambda pair: (-pair[0], pair[1]["resource"]))
    top = [c for _, c in agg_scores[:top_k]]
    planning_overhead = sum(_estimate_tokens(sq) for sq in subqueries) + 60
    context = "\n---\n".join(f"[{c['resource']}]\n{c['text']}" for c in top)
    latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    return {
        "context": context,
        "latency_ms": latency_ms,
        "tokens": planning_overhead + _estimate_tokens(context),
        "cited_sources": sorted({c["resource"] for c in top}),
        "verified_claims": 0,
        "total_claims_checked": len(top) or 1,
    }


def _run_engram_stack(
    root: Path,
    query: str,
    graph_nodes: dict[str, dict[str, Any]],
    claim_cache: dict[str, tuple[int, int]],
    tenant: str = "default",
    roles: set[str] | None = None,
    log_metrics: bool = False,
    use_qmd: bool = True,
) -> dict[str, Any]:
    t0 = time.perf_counter()
    caller_roles = roles or {"engram-reader"}
    search_res = egress_search(
        root,
        query,
        tenant=tenant,
        roles=caller_roles,
        mode="bm25",
        limit=8,
        log_metrics=log_metrics,
        use_qmd=use_qmd,
    )

    matched_paths: list[str] = [
        h["path"]
        for h in search_res["hits"]
        if str(h.get("path", "")).startswith("/wiki/") and not str(h.get("path", "")).startswith("/wiki/mocs/")
    ]
    q_toks = set(_tokenize(query))
    scored_nodes: list[tuple[int, str]] = []
    for path, node in graph_nodes.items():
        if not path.startswith("/wiki/") or path.startswith("/wiki/mocs/"):
            continue
        overlap = len(q_toks & node.get("tokens", set()))
        if overlap >= 1:
            scored_nodes.append((overlap, path))
    scored_nodes.sort(key=lambda pair: (-pair[0], pair[1]))
    for _, path in scored_nodes:
        if path not in matched_paths:
            matched_paths.append(path)
    seed_paths = matched_paths[:2]

    context_paths: list[str] = list(seed_paths)
    edge_lines: list[str] = []
    priority_rels = {"DEPENDS_ON": 0, "SUPERSEDES": 1, "CONTRADICTS": 2, "RELATED": 3, "SAME_AS": 4}
    for sp in seed_paths:
        node = graph_nodes.get(sp)
        if not node:
            continue
        dep_candidates: list[tuple[int, int, str]] = []
        for dst, rtypes in node.get("direct_edges", {}).items():
            if not dst.startswith("/wiki/") or dst.startswith("/wiki/mocs/"):
                continue
            prio = min(priority_rels.get(rt, 9) for rt in rtypes)
            dst_node = graph_nodes.get(dst, {})
            dst_ov = len(q_toks & dst_node.get("tokens", set()))
            dep_candidates.append((prio, -dst_ov, dst))
            for rt in sorted(rtypes):
                edge_lines.append(f"{sp} -[{rt}]-> {dst}")
        dep_candidates.sort()
        for _, _, dst in dep_candidates:
            if dst not in context_paths and len(context_paths) < 4:
                context_paths.append(dst)
        for te in node.get("typed_edges", []):
            vf = te.get("valid_from") or ""
            vt = te.get("valid_to") or ""
            if vf or vt:
                edge_lines.append(f"{sp} -[{te['rel_type']} valid_from={vf} valid_to={vt}]-> {te['target']}")

    snippets: list[str] = []
    cited_sources: set[str] = set()
    verified_claims = 0
    total_claims = 0

    for wp in context_paths:
        resolved, err = v.resolve_bundle_path(root, wp)
        if err or resolved is None or not resolved.is_file():
            continue
        text = resolved.read_text(encoding="utf-8-sig")
        fm = v.read_frontmatter(resolved) or {}
        for s in fm.get("sources") or []:
            if isinstance(s, dict) and isinstance(s.get("resource"), str):
                cited_sources.add(s["resource"])
        v_cnt, t_cnt = claim_cache.get(wp, (0, 0))
        verified_claims += v_cnt
        total_claims += t_cnt
        _, body = v.split_frontmatter(text)
        body_clean = re.sub(r"\n\[\^[^\]]+\]:.*$", "", body.strip(), flags=re.MULTILINE)
        sections = re.split(r"(?m)^(?=##\s+)", body_clean.strip())
        if len(sections) > 2:
            scored_sec = sorted(
                sections,
                key=lambda sec: (-sum(sec.casefold().count(tok) for tok in q_toks), len(sec)),
            )
            focused_body = "\n\n".join(scored_sec[:2])
        else:
            focused_body = body_clean.strip()
        snippets.append(f"[{wp} status={fm.get('status')}]\n{focused_body[:1600]}")

    full_context = "\n".join(edge_lines) + "\n\n" + "\n---\n".join(snippets)
    latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    return {
        "context": full_context,
        "latency_ms": latency_ms,
        "tokens": _estimate_tokens(full_context),
        "cited_sources": sorted(cited_sources),
        "verified_claims": verified_claims,
        "total_claims_checked": max(1, total_claims),
        "returned_paths": context_paths,
    }


def _score_task(task: dict[str, Any], result: dict[str, Any]) -> tuple[float, float]:
    ctx_norm = _norm_text(result["context"])
    expected_facts = [str(f) for f in (task.get("expected_facts") or [])]
    if expected_facts:
        matched = sum(1 for f in expected_facts if _norm_text(f) in ctx_norm)
        acc = matched / len(expected_facts)
    else:
        acc = 1.0

    align = result["verified_claims"] / max(1, result["total_claims_checked"])
    return round(acc, 4), round(align, 4)


def _load_claim_cache(root: Path) -> tuple[dict[str, tuple[int, int]], float]:
    cache: dict[str, tuple[int, int]] = {}
    nodes = list(v.iter_nodes(root))
    rep = v.Report()
    _, total_claims, stale_claims = v.validate_claims(root, nodes, rep)
    staleness_rate = round(stale_claims / total_claims, 4) if total_claims else 0.0

    claims_root = root / v.CLAIMS_DIR
    if claims_root.is_dir():
        for sc in sorted(claims_root.rglob("*.json")):
            try:
                data = json.loads(sc.read_text(encoding="utf-8-sig"))
                page = str(data.get("page", ""))
                claims = data.get("claims") or []
                valid_cnt = 0
                for cl in claims:
                    res, st, en, err = v.parse_span(cl.get("span"))
                    if err or not res or not st or not en:
                        continue
                    sf, ferr = v.resolve_bundle_path(root, res)
                    if ferr or not sf or not sf.is_file():
                        continue
                    actual, herr = v.compute_span_sha256(sf, st, en)
                    if not herr and actual == str(cl.get("span_sha256", "")).lower():
                        valid_cnt += 1
                if page:
                    cache[page] = (valid_cnt, len(claims))
            except Exception:
                continue
    return cache, staleness_rate


def _estimate_ingest_and_dream_tokens(root: Path) -> int:
    metrics_path = root / "metrics.jsonl"
    logged_total = 0
    if metrics_path.is_file():
        for line in metrics_path.read_text(encoding="utf-8-sig").splitlines():
            if not line.strip():
                continue
            try:
                ev = json.loads(line)
            except json.JSONDecodeError:
                continue
            if ev.get("event") in ("cost_per_ingest", "dream_consolidation"):
                logged_total += int(ev.get("tokens") or 0)
    if logged_total > 0:
        return logged_total
    src_tokens = 0
    sdir = root / "_sources"
    if sdir.is_dir():
        for p in sdir.glob("*.md"):
            if p.is_file():
                src_tokens += _estimate_tokens(p.read_text(encoding="utf-8-sig"))
    return max(1000, int(src_tokens * 1.25))


def run_benchmark(
    root: Path,
    tasks_path: Path | None = None,
    baseline: str = "all",
    log_to_metrics: bool = True,
    use_qmd: bool = False,
) -> dict[str, Any]:
    if baseline not in BASELINE_CHOICES:
        raise ValueError(f"Unsupported baseline {baseline!r}; choose from {BASELINE_CHOICES}")
    tasks_file = tasks_path or (root / "eval" / "golden_tasks.yaml")
    if not tasks_file.is_file():
        raise FileNotFoundError(f"golden_tasks.yaml not found at {tasks_file}")

    parsed = v.parse_yaml(tasks_file.read_text(encoding="utf-8-sig"))
    tasks = parsed.get("tasks") or []

    chunks = _load_source_chunks(root)
    graph_nodes = res_mod._load_graph_from_markdown(root)
    claim_cache, staleness_rate = _load_claim_cache(root)
    compile_dream_tokens = _estimate_ingest_and_dream_tokens(root)

    if baseline == "all":
        systems = ("engram_stack", "baseline_grep", "baseline_decomp_rag")
    elif baseline == "grep":
        systems = ("engram_stack", "baseline_grep")
    elif baseline == "decomp-rag":
        systems = ("engram_stack", "baseline_decomp_rag")
    else:
        systems = ("engram_stack",)

    per_system: dict[str, list[dict[str, Any]]] = {s: [] for s in systems}

    for task in tasks:
        q = str(task["query"])
        runs: dict[str, dict[str, Any]] = {}
        if "engram_stack" in systems:
            runs["engram_stack"] = _run_engram_stack(
                root, q, graph_nodes, claim_cache, log_metrics=log_to_metrics, use_qmd=use_qmd
            )
        if "baseline_grep" in systems:
            runs["baseline_grep"] = _run_plain_grep(root, q, chunks)
        if "baseline_decomp_rag" in systems:
            runs["baseline_decomp_rag"] = _run_decomp_rag(root, q, chunks)

        for name in systems:
            res = runs[name]
            acc, align = _score_task(task, res)
            per_system[name].append(
                {
                    "id": task["id"],
                    "category": task["category"],
                    "accuracy": acc,
                    "claim_citation_alignment": align,
                    "latency_ms": res["latency_ms"],
                    "tokens": res["tokens"],
                }
            )

    summary: dict[str, Any] = {}
    for name in systems:
        rows = per_system[name]
        n = max(1, len(rows))
        by_cat: dict[str, float] = {}
        for cat in ("single_fact", "multi_hop", "contradiction_temporal"):
            cat_rows = [r for r in rows if r["category"] == cat]
            if cat_rows:
                by_cat[cat] = round(sum(r["accuracy"] for r in cat_rows) / len(cat_rows), 4)
        summary[name] = {
            "task_count": len(rows),
            "accuracy": round(sum(r["accuracy"] for r in rows) / n, 4),
            "accuracy_by_category": by_cat,
            "claim_citation_alignment": round(sum(r["claim_citation_alignment"] for r in rows) / n, 4),
            "avg_latency_ms": round(sum(r["latency_ms"] for r in rows) / n, 2),
            "total_tokens": sum(r["tokens"] for r in rows),
            "avg_tokens_per_query": round(sum(r["tokens"] for r in rows) / n, 1),
        }

    compare_key = "baseline_decomp_rag" if "baseline_decomp_rag" in summary else (
        "baseline_grep" if "baseline_grep" in summary else None
    )
    saved_vs_baseline = (
        summary[compare_key]["avg_tokens_per_query"]
        - summary["engram_stack"]["avg_tokens_per_query"]
        if compare_key
        else 0.0
    )
    break_even_queries = (
        round(compile_dream_tokens / saved_vs_baseline, 1)
        if saved_vs_baseline > 0
        else None
    )

    report = {
        "task_count": len(tasks),
        "baseline": baseline,
        "claim_staleness_rate": staleness_rate,
        "compile_and_dream_tokens": compile_dream_tokens,
        "tokens_saved_per_query": round(saved_vs_baseline, 1),
        "break_even_amortization_queries": break_even_queries,
        "systems": summary,
    }

    if log_to_metrics:
        log_metric(
            root,
            "benchmark_run",
            task_count=len(tasks),
            baseline=baseline,
            engram_accuracy=summary["engram_stack"]["accuracy"],
            grep_accuracy=summary.get("baseline_grep", {}).get("accuracy"),
            decomp_rag_accuracy=summary.get("baseline_decomp_rag", {}).get("accuracy"),
            engram_claim_citation_alignment=summary["engram_stack"]["claim_citation_alignment"],
            engram_avg_latency_ms=summary["engram_stack"]["avg_latency_ms"],
            engram_total_tokens=summary["engram_stack"]["total_tokens"],
            compile_and_dream_tokens=compile_dream_tokens,
            break_even_amortization_queries=break_even_queries,
            claim_staleness_rate=staleness_rate,
        )

    return report


def add_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--root", type=Path, default=v.DEFAULT_ROOT)
    parser.add_argument("--tasks", type=Path, default=None)
    parser.add_argument(
        "--baseline",
        choices=BASELINE_CHOICES,
        default="all",
        help="Control baseline(s) to evaluate alongside engram (default: all)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Run locally without appending to metrics.jsonl",
    )
    parser.add_argument("--no-metrics", action="store_true")
    parser.add_argument("--json", action="store_true")


def run(args: argparse.Namespace) -> int:
    root = args.root.resolve()
    log_to_metrics = not (args.no_metrics or args.dry_run)
    try:
        rep = run_benchmark(
            root,
            tasks_path=args.tasks.resolve() if args.tasks else None,
            baseline=args.baseline,
            log_to_metrics=log_to_metrics,
        )
    except (FileNotFoundError, ValueError) as exc:
        print(f"bench: {exc}", file=sys.stderr)
        return 2

    if args.json:
        print(json.dumps(rep, indent=2))
    else:
        print(
            f"engram benchmark ({rep['task_count']} tasks, baseline={rep['baseline']}, "
            f"staleness={rep['claim_staleness_rate']}, compile+dream={rep['compile_and_dream_tokens']} tok, "
            f"break_even={rep['break_even_amortization_queries']} queries):"
        )
        for sys_name, stats in rep["systems"].items():
            print(
                f"  {sys_name:22s} acc={stats['accuracy']:.3f} cite={stats['claim_citation_alignment']:.3f} "
                f"lat={stats['avg_latency_ms']:.2f}ms tok={stats['total_tokens']} ({stats['accuracy_by_category']})"
            )
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Run continuous no-wiki control benchmark over golden_tasks.yaml."
    )
    add_arguments(parser)
    return run(parser.parse_args(argv))


if __name__ == "__main__":
    raise SystemExit(main())
