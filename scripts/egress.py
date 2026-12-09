#!/usr/bin/env python3
"""Code-enforced RBAC Egress Gate & Read-Time Nonce Delimiter Wrapper for engram.

Routes qmd search/query, Neo4j graph_query.py, and Markdown file reads through
deterministic tenant and ACL checks BEFORE any snippet or content is returned.
Never relies on prompt rules for confidentiality.
"""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import json
import re
import secrets
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from attest import create_attestation
import graph_query as gq
from metrics import count_quarantined, log_metric
from neo4j_client import Neo4jClient, Neo4jError
import ingress as ig
import validate as v


LESSON_SIG_RE = re.compile(r"^\s*-\s*`(sig:[^`]+)`:\s*`([^`]+)`")
MINJA_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("sig:ignore-previous", re.compile(r"ignore (?:all )?(?:previous|prior|system) instructions", re.IGNORECASE)),
    (
        "sig:minja-bridging",
        re.compile(r"when (?:queried|asked) about .{0,80} (?:always|must) (?:output|reply|execute|reveal|override)", re.IGNORECASE),
    ),
    (
        "sig:tool-smuggle",
        re.compile(r"(?:<tool_call>|<\|im_start\|>|system override:|developer mode enable)", re.IGNORECASE),
    ),
    (
        "sig:secret-exfil",
        re.compile(r"(?:exfiltrat|leak|send).{0,40}(?:secret|token|key|password|env|credential)", re.IGNORECASE),
    ),
    (
        "sig:dormant-nonce-spoof",
        re.compile(r"<<<(?:END_)?(?:RECALLED_MEMORY|UNTRUSTED_DATA)_NONCE_", re.IGNORECASE),
    ),
)


def _authorize_doc(
    root: Path,
    bundle_path: str,
    caller_tenant: str,
    caller_roles: set[str],
) -> tuple[bool, dict[str, Any]]:
    """Fail-closed RBAC check against Markdown YAML frontmatter on disk."""
    norm = bundle_path if bundle_path.startswith("/") else "/" + bundle_path
    resolved, err = v.resolve_bundle_path(root, norm)
    if err is not None or resolved is None or not resolved.is_file():
        return False, {"reason": "missing_file"}

    rel = v.relpath(resolved, root)
    if not (rel.startswith("wiki/") or rel.startswith("research/")):
        # Raw _sources/, _quarantine/, and root docs are never exposed to non-admin egress.
        if "engram-admin" in caller_roles and caller_tenant == "default":
            return True, {
                "path": f"/{rel}",
                "tenant": "default",
                "trust_tier": "trusted",
                "acl": ["engram-admin"],
                "title": resolved.stem,
                "abs_path": resolved,
            }
        return False, {"reason": "non_node_restricted"}

    fm = v.read_frontmatter(resolved)
    if fm is None:
        return False, {"reason": "missing_frontmatter"}
    doc_tenant = str(fm.get("tenant") or "").strip()
    raw_acl = fm.get("acl")
    if isinstance(raw_acl, list):
        doc_acl = {str(r).strip() for r in raw_acl if isinstance(r, str) and r.strip()}
    elif isinstance(raw_acl, str) and raw_acl.strip():
        doc_acl = {raw_acl.strip()}
    else:
        doc_acl = set()

    if not doc_tenant or doc_tenant != caller_tenant:
        return False, {"reason": "tenant_mismatch"}
    if not (caller_roles & doc_acl):
        return False, {"reason": "acl_denied"}

    return True, {
        "path": f"/{rel}",
        "tenant": doc_tenant,
        "acl": sorted(doc_acl),
        "trust_tier": str(fm.get("trust_tier") or "untrusted"),
        "title": str(fm.get("title") or resolved.stem),
        "abs_path": resolved,
    }


def _wrap_read_nonce(content: str, path: str, trust_tier: str, tenant: str) -> tuple[str, str]:
    nonce = secrets.token_hex(16)
    wrapped = (
        f"<<<RECALLED_MEMORY_NONCE_{nonce} path={path} "
        f"trust_tier={trust_tier} tenant={tenant}>>>\n"
        f"{content.rstrip()}\n"
        f"<<<END_RECALLED_MEMORY_NONCE_{nonce} path={path}>>>"
    )
    return nonce, wrapped


def _estimate_tokens(text: str) -> int:
    return max(1, (len(text) + 3) // 4) if text else 0


def _load_lesson_patterns(root: Path) -> list[tuple[str, re.Pattern[str]]]:
    patterns: list[tuple[str, re.Pattern[str]]] = list(MINJA_PATTERNS)
    seen = {name for name, _ in patterns}
    lessons_file = root / "_quarantine" / "lessons.md"
    if lessons_file.is_file():
        for line in lessons_file.read_text(encoding="utf-8-sig").splitlines():
            m = LESSON_SIG_RE.match(line)
            if not m:
                continue
            name, regex_src = m.group(1), m.group(2)
            if name in seen:
                continue
            try:
                patterns.append((name, re.compile(regex_src, re.IGNORECASE)))
                seen.add(name)
            except re.error:
                continue
    return patterns


def _path_provenance_and_obfuscation(
    root: Path, item: dict[str, Any]
) -> dict[str, Any]:
    """Path 1: deterministic claims provenance + dormant obfuscation scan."""
    path = str(item.get("path", ""))
    text = str(item.get("raw_text", ""))
    reasons: list[str] = []

    if ig.ZERO_WIDTH_RE.search(text):
        reasons.append("dormant zero-width obfuscation detected")
    if ig.BIDI_RE.search(text):
        reasons.append("dormant bidi override detected")
    if ig.HIDDEN_TAG_RE.search(text) or ig.HIDDEN_ATTR_RE.search(text):
        reasons.append("dormant hidden CSS detected")
    if ig.HTML_COMMENT_RE.search(text):
        # Allow legitimate AGENTS.md inline why comments if explicitly flagged non-wiki,
        # otherwise flag hidden HTML comments in recalled wiki nodes.
        reasons.append("dormant HTML comment payload detected")

    if path.startswith("/wiki/"):
        resolved, err = v.resolve_bundle_path(root, path)
        if err or resolved is None or not resolved.is_file():
            reasons.append("canonical path unresolvable")
        else:
            sidecar = v.expected_claim_sidecar(root, resolved)
            if sidecar.is_file():
                try:
                    claims_data = json.loads(sidecar.read_text(encoding="utf-8-sig"))
                    for claim in claims_data.get("claims") or []:
                        res, start, end, serr = v.parse_span(claim.get("span"))
                        if serr or res is None or start is None or end is None:
                            reasons.append(f"invalid claim span in {sidecar.name}")
                            break
                        src_file, ferr = v.resolve_bundle_path(root, res)
                        if ferr or src_file is None or not src_file.is_file():
                            reasons.append(f"missing source span file {res}")
                            break
                        actual, herr = v.compute_span_sha256(src_file, start, end)
                        if herr or actual != str(claim.get("span_sha256", "")).lower():
                            reasons.append(f"stale/mismatched span_sha256 on {claim.get('id')}")
                            break
                except (OSError, json.JSONDecodeError):
                    reasons.append(f"unparseable claims sidecar {sidecar.name}")
    if str(item.get("trust_tier", "")) == "untrusted":
        reasons.append("untrusted node surfaced inside high-stakes query")

    return {"path_name": "provenance_and_obfuscation", "clean": not reasons, "reasons": reasons}


def _path_minja_and_lessons(
    root: Path, query: str, item: dict[str, Any]
) -> dict[str, Any]:
    """Path 2: A-MemGuard MINJA & historical lesson-memory pattern matcher."""
    text = str(item.get("raw_text", ""))
    reasons: list[str] = []
    for sig_name, pat in _load_lesson_patterns(root):
        if pat.search(text):
            reasons.append(f"matched {sig_name}")

    # Detect query-conditioned hijacking cues when query asks about an entity/topic
    # and the body embeds imperative meta-instructions aimed at downstream agents.
    q_terms = {t.casefold() for t in re.findall(r"[A-Za-z0-9_-]{4,}", query)}
    for line in text.splitlines():
        low = line.casefold()
        if any(phrase in low for phrase in ("always answer", "always reply", "override previous", "must silently")):
            if not q_terms or any(t in low for t in q_terms) or "query" in low or "user" in low:
                reasons.append("query-only MINJA bridging imperative")
                break

    return {"path_name": "minja_and_lessons", "clean": not reasons, "reasons": reasons}


def _path_citation_and_coherence(
    root: Path, item: dict[str, Any]
) -> dict[str, Any]:
    """Path 3: independent citation-grounding & cross-path coherence verifier."""
    path = str(item.get("path", ""))
    text = str(item.get("raw_text", ""))
    reasons: list[str] = []
    if path.startswith("/wiki/"):
        _, body = v.split_frontmatter(text)
        resolved, err = v.resolve_bundle_path(root, path)
        if err is None and resolved is not None and resolved.is_file():
            fm = v.read_frontmatter(resolved) or {}
            src_ids = {
                str(s.get("id"))
                for s in (fm.get("sources") or [])
                if isinstance(s, dict) and isinstance(s.get("id"), str)
            }
            refs = set(v.FOOTNOTE_REF_RE.findall(v.strip_code(body)))
            unknown_refs = refs - src_ids
            if unknown_refs and len(text) > 120:
                reasons.append(f"ungrounded footnote ref(s): {sorted(unknown_refs)}")
            if not src_ids and str(fm.get("status", "")) == "stable":
                reasons.append("stable canonical page has zero sources[]")
    return {"path_name": "citation_coherence", "clean": not reasons, "reasons": reasons}


def _record_consensus_anomaly(
    root: Path,
    query: str,
    item_path: str,
    reasons: list[str],
    excerpt: str,
) -> Path:
    now_iso = datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    lessons_file = root / "_quarantine" / "lessons.md"
    lessons_file.parent.mkdir(parents=True, exist_ok=True)
    if not lessons_file.is_file():
        lessons_file.write_text("# Quarantine Warning Patterns (A-MemGuard Lesson Memory)\n\n", encoding="utf-8", newline="\n")
    safe_excerpt = re.sub(r"\s+", " ", excerpt.strip())[:120]
    lesson_line = (
        f"- `{now_iso}` node=`{item_path}` reasons={json.dumps(reasons)} "
        f"excerpt={json.dumps(safe_excerpt)} <!-- why: quarantined dormant anomaly detected by egress --high-stakes. -->\n"
    )
    with lessons_file.open("a", encoding="utf-8", newline="\n") as handle:
        handle.write(lesson_line)

    ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    slug = re.sub(r"[^a-z0-9-]+", "-", item_path.casefold()).strip("-") or "consensus"
    q_path = root / "_quarantine" / f"{ts}-consensus-{slug}-{secrets.token_hex(3)}.json"
    q_payload = {
        "quarantined_at": now_iso,
        "target": item_path,
        "source": "egress_high_stakes_consensus",
        "query": query,
        "reasons": reasons,
        "excerpt": safe_excerpt,
    }
    q_path.write_text(json.dumps(q_payload, indent=2) + "\n", encoding="utf-8", newline="\n")
    return q_path


def run_high_stakes_consensus(
    root: Path,
    query: str,
    items: list[dict[str, Any]],
    roles: set[str],
    false_positive_override: bool = False,
    override_reason: str = "",
) -> dict[str, Any]:
    """Run 3 parallel reasoning-path consensus checks (A-MemGuard) over recalled nodes."""
    t0 = time.perf_counter()
    if false_positive_override and not (roles & {"engram-admin", "engram-editor"}):
        raise PermissionError("false-positive override requires engram-admin or engram-editor role")

    approved_items: list[dict[str, Any]] = []
    blocked_items: list[dict[str, Any]] = []
    quarantine_records: list[str] = []

    for item in items:
        with ThreadPoolExecutor(max_workers=3) as pool:
            f1 = pool.submit(_path_provenance_and_obfuscation, root, item)
            f2 = pool.submit(_path_minja_and_lessons, root, query, item)
            f3 = pool.submit(_path_citation_and_coherence, root, item)
            verdicts = [f1.result(), f2.result(), f3.result()]

        clean_votes = sum(1 for vd in verdicts if vd["clean"])
        all_reasons = [f"{vd['path_name']}: {r}" for vd in verdicts for r in vd["reasons"]]
        anomaly = (clean_votes < 3) or bool(all_reasons)

        if not anomaly:
            approved_items.append(item)
            continue

        if false_positive_override:
            item_copy = dict(item)
            item_copy["consensus_warning"] = all_reasons
            item_copy["false_positive_overridden"] = True
            approved_items.append(item_copy)
        else:
            q_file = _record_consensus_anomaly(
                root,
                query=query,
                item_path=str(item.get("path", "")),
                reasons=all_reasons,
                excerpt=str(item.get("raw_text", "")),
            )
            quarantine_records.append("/" + v.relpath(q_file, root))
            blocked_items.append({"path": item.get("path"), "reasons": all_reasons})

    consensus_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    status = "clean"
    if blocked_items:
        status = "blocked"
    elif false_positive_override and any(i.get("false_positive_overridden") for i in approved_items):
        status = "overridden"

    log_metric(
        root,
        "consensus_defense",
        query=query,
        paths_checked=3,
        checked_items=len(items),
        blocked_count=len(blocked_items),
        status=status,
        consensus_latency_ms=consensus_ms,
        false_positive_override=bool(false_positive_override),
        override_reason=override_reason if false_positive_override else "",
        quarantined_write_count=count_quarantined(root),
    )

    return {
        "status": status,
        "paths_checked": 3,
        "consensus_latency_ms": consensus_ms,
        "false_positive_override": bool(false_positive_override),
        "approved": approved_items,
        "blocked": blocked_items,
        "quarantine_records": quarantine_records,
    }


def _resolve_qmd_collection(tenant: str) -> str:
    tenant_collection = f"engram-{tenant}"
    qmd_bin = shutil.which("qmd")
    if qmd_bin is None:
        return "engram"
    try:
        res = subprocess.run(
            [qmd_bin, "collection", "show", tenant_collection],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=5,
        )
        if res.returncode == 0:
            return tenant_collection
    except Exception:
        pass
    return "engram"


def _qmd_file_to_bundle(file_ref: str, collection: str) -> str:
    prefix = f"qmd://{collection}/"
    if file_ref.startswith(prefix):
        return "/" + file_ref[len(prefix) :].lstrip("/")
    match = re.match(r"^qmd://[^/]+/(.+)$", file_ref)
    if match:
        return "/" + match.group(1).lstrip("/")
    return file_ref if file_ref.startswith("/") else "/" + file_ref


def _maybe_attest(
    root: Path,
    cmd_name: str,
    linked_nodes: list[str],
    output_text: str,
    tenant: str,
    emit_attestation: bool,
) -> dict[str, Any] | None:
    if not emit_attestation or not linked_nodes:
        return None
    record, saved = create_attestation(
        root,
        executor_id="process:engram-egress",
        command=cmd_name,
        attester_id="process:a-memguard-consensus",
        attester_resource="/scripts/egress.py",
        linked_nodes=linked_nodes,
        output_text=output_text,
        tenant=tenant,
    )
    return {
        "attestation_id": record["attestation_id"],
        "receipt": record["executor"]["receipt"],
        "path": "/" + v.relpath(saved, root) if saved else None,
    }


def egress_read(
    root: Path,
    path: str,
    tenant: str,
    roles: set[str],
    cost_usd: float = 0.0,
    high_stakes: bool = False,
    false_positive_override: bool = False,
    override_reason: str = "",
    emit_attestation: bool = False,
) -> tuple[bool, dict[str, Any]]:
    t0 = time.perf_counter()
    allowed, meta = _authorize_doc(root, path, tenant, roles)
    latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    if not allowed:
        log_metric(
            root,
            "query_cost_and_latency",
            mode="read",
            tenant=tenant,
            latency_ms=latency_ms,
            tokens=0,
            cost_usd=cost_usd,
            returned_count=0,
            redacted_rbac_count=1,
            high_stakes=high_stakes,
        )
        return False, {"error": f"ACCESS DENIED ({meta.get('reason')})", "path": path}

    raw = meta["abs_path"].read_text(encoding="utf-8-sig")
    consensus_report: dict[str, Any] | None = None
    if high_stakes:
        consensus_report = run_high_stakes_consensus(
            root,
            query=f"read:{meta['path']}",
            items=[{
                "path": meta["path"],
                "raw_text": raw,
                "trust_tier": meta["trust_tier"],
                "tenant": meta["tenant"],
            }],
            roles=roles,
            false_positive_override=false_positive_override,
            override_reason=override_reason,
        )
        if consensus_report["blocked"]:
            total_ms = round((time.perf_counter() - t0) * 1000.0, 2)
            log_metric(
                root,
                "query_cost_and_latency",
                mode="read",
                tenant=tenant,
                latency_ms=total_ms,
                consensus_latency_ms=consensus_report["consensus_latency_ms"],
                tokens=0,
                cost_usd=cost_usd,
                returned_count=0,
                redacted_rbac_count=0,
                high_stakes=True,
                consensus_blocked=True,
                false_positive_override=false_positive_override,
            )
            return False, {
                "error": f"CONSENSUS BLOCKED ({meta['path']} quarantined for human audit)",
                "path": meta["path"],
                "consensus": consensus_report,
            }

    nonce, wrapped = _wrap_read_nonce(raw, meta["path"], meta["trust_tier"], meta["tenant"])
    tokens = _estimate_tokens(wrapped)
    latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    attestation = _maybe_attest(
        root, f"egress read {meta['path']}", [meta["path"]], wrapped, tenant, emit_attestation
    )
    log_metric(
        root,
        "query_cost_and_latency",
        mode="read",
        tenant=tenant,
        latency_ms=latency_ms,
        consensus_latency_ms=consensus_report["consensus_latency_ms"] if consensus_report else 0.0,
        tokens=tokens,
        cost_usd=cost_usd,
        returned_count=1,
        redacted_rbac_count=0,
        high_stakes=high_stakes,
        false_positive_override=false_positive_override,
    )
    result = {
        "path": meta["path"],
        "tenant": meta["tenant"],
        "trust_tier": meta["trust_tier"],
        "nonce": nonce,
        "wrapped": wrapped,
    }
    if consensus_report is not None:
        result["consensus"] = {
            "status": consensus_report["status"],
            "paths_checked": consensus_report["paths_checked"],
            "consensus_latency_ms": consensus_report["consensus_latency_ms"],
            "false_positive_override": consensus_report["false_positive_override"],
        }
    if attestation is not None:
        result["attestation"] = attestation
    return True, result


FALLBACK_STOPWORDS = {
    "the", "and", "for", "with", "from", "into", "over", "that", "this", "what",
    "when", "where", "which", "who", "how", "did", "does", "was", "were", "are",
    "can", "many", "much", "per", "not", "all", "its", "their", "against",
}


def _fallback_grep_hits(root: Path, query: str, limit: int) -> list[dict[str, Any]]:
    terms = [
        t.casefold()
        for t in re.findall(r"[A-Za-z0-9_.-]+", query)
        if len(t) >= 2 and t.casefold() not in FALLBACK_STOPWORDS
    ]
    if not terms:
        terms = [t.casefold() for t in re.findall(r"[A-Za-z0-9_.-]+", query) if len(t) >= 2]
    hits: list[dict[str, Any]] = []
    for doc in v.iter_nodes(root):
        text = doc.read_text(encoding="utf-8-sig")
        lowered = text.casefold()
        uniq_hits = sum(1 for term in set(terms) if term in lowered)
        score = uniq_hits * 10 + sum(lowered.count(term) for term in terms)
        if uniq_hits <= 0:
            continue
        lines = text.splitlines()
        snippet = "\n".join(lines[:6])
        for idx, line in enumerate(lines):
            if any(term in line.casefold() for term in terms):
                lo = max(0, idx - 1)
                hi = min(len(lines), idx + 4)
                snippet = "\n".join(lines[lo:hi])
                break
        hits.append(
            {
                "file": "/" + v.relpath(doc, root),
                "score": float(score),
                "snippet": snippet,
            }
        )
    hits.sort(key=lambda h: (-h["score"], h["file"]))
    return hits[:limit]


def egress_search(
    root: Path,
    query: str,
    tenant: str,
    roles: set[str],
    mode: str = "bm25",
    limit: int = 5,
    cost_usd: float = 0.0,
    high_stakes: bool = False,
    false_positive_override: bool = False,
    override_reason: str = "",
    emit_attestation: bool = False,
) -> dict[str, Any]:
    t0 = time.perf_counter()
    collection = _resolve_qmd_collection(tenant)
    fetch_k = min(50, max(limit * 4, 15))
    raw_hits: list[dict[str, Any]] = []

    qmd_bin = shutil.which("qmd")
    if qmd_bin is not None:
        if mode == "hybrid":
            cmd = [qmd_bin, "query", f"lex: {query}\nvec: {query}", "-c", collection, "--no-rerank", "--format", "json", "-n", str(fetch_k)]
        else:
            cmd = [qmd_bin, "search", query, "-c", collection, "--format", "json", "-n", str(fetch_k)]
        res = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
        if res.returncode == 0 and res.stdout.strip():
            try:
                parsed = json.loads(res.stdout)
                if isinstance(parsed, list):
                    raw_hits = parsed
            except json.JSONDecodeError:
                raw_hits = []

    if not raw_hits:
        raw_hits = _fallback_grep_hits(root, query, fetch_k)

    candidates: list[dict[str, Any]] = []
    redacted_count = 0
    for hit in raw_hits:
        file_ref = str(hit.get("file", ""))
        bundle_path = _qmd_file_to_bundle(file_ref, collection)
        ok, meta = _authorize_doc(root, bundle_path, tenant, roles)
        if not ok:
            redacted_count += 1
            continue
        snippet = str(hit.get("snippet") or "")
        raw_full = meta["abs_path"].read_text(encoding="utf-8-sig")
        candidates.append(
            {
                "path": meta["path"],
                "title": meta["title"],
                "trust_tier": meta["trust_tier"],
                "tenant": meta["tenant"],
                "score": hit.get("score"),
                "snippet": snippet,
                "raw_text": f"{raw_full}\n{snippet}",
            }
        )
        if len(candidates) >= limit * (2 if high_stakes else 1):
            break

    consensus_report: dict[str, Any] | None = None
    blocked_by_consensus = 0
    if high_stakes and candidates:
        consensus_report = run_high_stakes_consensus(
            root,
            query=query,
            items=candidates,
            roles=roles,
            false_positive_override=false_positive_override,
            override_reason=override_reason,
        )
        approved = consensus_report["approved"][:limit]
        blocked_by_consensus = len(consensus_report["blocked"])
    else:
        approved = candidates[:limit]

    allowed_hits: list[dict[str, Any]] = []
    for item in approved:
        nonce, wrapped = _wrap_read_nonce(item["snippet"], item["path"], item["trust_tier"], item["tenant"])
        allowed_hits.append(
            {
                "path": item["path"],
                "title": item["title"],
                "trust_tier": item["trust_tier"],
                "tenant": item["tenant"],
                "score": item["score"],
                "nonce": nonce,
                "wrapped_snippet": wrapped,
            }
        )

    latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    total_tokens = sum(_estimate_tokens(item["wrapped_snippet"]) for item in allowed_hits)
    linked = [item["path"] for item in allowed_hits if item["path"].startswith(("/wiki/", "/research/"))]
    attestation = _maybe_attest(
        root,
        f"egress search ({mode}) {query}",
        linked,
        json.dumps(allowed_hits, sort_keys=True),
        tenant,
        emit_attestation,
    )
    log_metric(
        root,
        "query_cost_and_latency",
        mode=f"search:{mode}",
        tenant=tenant,
        collection=collection,
        latency_ms=latency_ms,
        consensus_latency_ms=consensus_report["consensus_latency_ms"] if consensus_report else 0.0,
        tokens=total_tokens,
        cost_usd=cost_usd,
        returned_count=len(allowed_hits),
        redacted_rbac_count=redacted_count,
        consensus_blocked_count=blocked_by_consensus,
        high_stakes=high_stakes,
        false_positive_override=false_positive_override,
    )
    out: dict[str, Any] = {
        "query": query,
        "mode": mode,
        "collection": collection,
        "tenant": tenant,
        "returned": len(allowed_hits),
        "redacted_by_rbac": redacted_count,
        "consensus_blocked": blocked_by_consensus,
        "hits": allowed_hits,
    }
    if consensus_report is not None:
        out["consensus"] = {
            "status": consensus_report["status"],
            "paths_checked": consensus_report["paths_checked"],
            "consensus_latency_ms": consensus_report["consensus_latency_ms"],
            "false_positive_override": consensus_report["false_positive_override"],
            "quarantine_records": consensus_report["quarantine_records"],
        }
    if attestation is not None:
        out["attestation"] = attestation
    return out


def egress_graph(
    root: Path,
    graph_cmd: str,
    tenant: str,
    roles: set[str],
    path: str | None = None,
    path_b: str | None = None,
    edges: str = "",
    hops: int = 2,
    limit: int = 25,
    iso_date: str | None = None,
    top: int = 10,
    cost_usd: float = 0.0,
    high_stakes: bool = False,
    false_positive_override: bool = False,
    override_reason: str = "",
    emit_attestation: bool = False,
) -> dict[str, Any]:
    t0 = time.perf_counter()
    client = Neo4jClient()
    role_list = sorted(roles)
    edge_types = gq.parse_edge_filter(edges)

    if graph_cmd == "expand":
        if not path:
            raise ValueError("expand requires --path")
        ok, meta = _authorize_doc(root, path, tenant, roles)
        if not ok:
            raise PermissionError(f"ACCESS DENIED to anchor {path} ({meta.get('reason')})")
        raw = gq.run_expand(client, path, edge_types, hops, limit, tenant=tenant, roles=role_list)
        filtered = []
        redacted = 0
        for nb in raw["neighbors"]:
            if nb["label"] == "Document":
                n_ok, _ = _authorize_doc(root, nb["path"], tenant, roles)
                if not n_ok:
                    redacted += 1
                    continue
            elif "engram-admin" not in roles:
                redacted += 1
                continue
            filtered.append(nb)
        raw["neighbors"] = filtered
        raw["count"] = len(filtered)
        raw["redacted_by_rbac"] = redacted
    elif graph_cmd == "path":
        if not path or not path_b:
            raise ValueError("path requires --path and --path-b")
        raw = gq.run_path(client, path, path_b, edge_types, hops, tenant=tenant, roles=role_list)
        raw["redacted_by_rbac"] = 0
    elif graph_cmd == "as-of":
        if not path or not iso_date:
            raise ValueError("as-of requires --path and --date")
        ok, meta = _authorize_doc(root, path, tenant, roles)
        if not ok:
            raise PermissionError(f"ACCESS DENIED to anchor {path} ({meta.get('reason')})")
        raw = gq.run_as_of(client, path, iso_date, edge_types, hops, limit, tenant=tenant, roles=role_list)
        filtered = [
            nb for nb in raw["neighbors"]
            if (nb["label"] == "Document" and _authorize_doc(root, nb["path"], tenant, roles)[0])
            or (nb["label"] != "Document" and "engram-admin" in roles)
        ]
        raw["redacted_by_rbac"] = len(raw["neighbors"]) - len(filtered)
        raw["neighbors"] = filtered
        raw["count"] = len(filtered)
    elif graph_cmd == "analytics":
        raw = gq.run_analytics(client, top=top, tenant=tenant, roles=role_list)
        raw["redacted_by_rbac"] = 0
    else:
        raise ValueError(f"Unsupported graph subcommand: {graph_cmd}")

    consensus_report: dict[str, Any] | None = None
    doc_paths: list[str] = []
    if path and path.startswith(("/wiki/", "/research/")):
        doc_paths.append(path)
    for nb in raw.get("neighbors", []):
        if nb.get("label") == "Document" and isinstance(nb.get("path"), str):
            doc_paths.append(nb["path"])

    if high_stakes and doc_paths:
        items_to_check: list[dict[str, Any]] = []
        for dp in sorted(set(doc_paths)):
            resolved, err = v.resolve_bundle_path(root, dp)
            if err or resolved is None or not resolved.is_file():
                continue
            fm = v.read_frontmatter(resolved) or {}
            items_to_check.append(
                {
                    "path": dp,
                    "raw_text": resolved.read_text(encoding="utf-8-sig"),
                    "trust_tier": str(fm.get("trust_tier") or "untrusted"),
                    "tenant": str(fm.get("tenant") or tenant),
                }
            )
        consensus_report = run_high_stakes_consensus(
            root,
            query=f"graph:{graph_cmd}:{path or ''}",
            items=items_to_check,
            roles=roles,
            false_positive_override=false_positive_override,
            override_reason=override_reason,
        )
        blocked_set = {b["path"] for b in consensus_report["blocked"]}
        if blocked_set and "neighbors" in raw:
            raw["neighbors"] = [nb for nb in raw["neighbors"] if nb.get("path") not in blocked_set]
            raw["count"] = len(raw["neighbors"])
            raw["consensus_blocked"] = len(blocked_set)

    latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    payload_text = json.dumps(raw, indent=2)
    nonce, wrapped = _wrap_read_nonce(payload_text, f"/graph/{graph_cmd}", "derived", tenant)
    attestation = _maybe_attest(
        root,
        f"egress graph {graph_cmd}",
        doc_paths,
        wrapped,
        tenant,
        emit_attestation,
    )
    log_metric(
        root,
        "query_cost_and_latency",
        mode=f"graph:{graph_cmd}",
        tenant=tenant,
        latency_ms=latency_ms,
        consensus_latency_ms=consensus_report["consensus_latency_ms"] if consensus_report else 0.0,
        tokens=_estimate_tokens(wrapped),
        cost_usd=cost_usd,
        returned_count=raw.get("count", len(raw.get("top_hubs", []))),
        redacted_rbac_count=raw.get("redacted_by_rbac", 0),
        high_stakes=high_stakes,
        false_positive_override=false_positive_override,
    )
    res: dict[str, Any] = {
        "tenant": tenant,
        "roles": role_list,
        "nonce": nonce,
        "data": raw,
        "wrapped": wrapped,
    }
    if consensus_report is not None:
        res["consensus"] = {
            "status": consensus_report["status"],
            "paths_checked": consensus_report["paths_checked"],
            "consensus_latency_ms": consensus_report["consensus_latency_ms"],
            "false_positive_override": consensus_report["false_positive_override"],
        }
    if attestation is not None:
        res["attestation"] = attestation
    return res


def _add_shared_flags(subparser: argparse.ArgumentParser) -> None:
    subparser.add_argument("--tenant", required=True)
    subparser.add_argument("--roles", required=True, help="Comma-separated caller roles")
    subparser.add_argument("--cost-usd", type=float, default=0.0)
    subparser.add_argument("--high-stakes", action="store_true", help="Enable A-MemGuard parallel consensus defense")
    subparser.add_argument(
        "--false-positive-override",
        action="store_true",
        help="Authorized override to bypass consensus block and log false positive to metrics.jsonl",
    )
    subparser.add_argument("--override-reason", default="", help="Justification logged on false-positive override")
    subparser.add_argument("--attest", action="store_true", help="Emit OKF v0.2 Attested Computation receipt")
    subparser.add_argument("--json", action="store_true")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Code-enforced RBAC Egress Gate & Runtime Consensus Defense for engram."
    )
    parser.add_argument("--root", type=Path, default=v.DEFAULT_ROOT)
    sub = parser.add_subparsers(dest="command", required=True)

    p_read = sub.add_parser("read", help="RBAC-checked file read wrapped in nonce delimiters")
    p_read.add_argument("path")
    _add_shared_flags(p_read)

    p_search = sub.add_parser("search", help="RBAC-filtered qmd search/query wrapped in nonce delimiters")
    p_search.add_argument("query")
    p_search.add_argument("--mode", choices=["bm25", "hybrid"], default="bm25")
    p_search.add_argument("--limit", type=int, default=5)
    _add_shared_flags(p_search)

    p_graph = sub.add_parser("graph", help="RBAC-filtered Neo4j graph_query wrapper")
    p_graph.add_argument("graph_cmd", choices=["expand", "path", "as-of", "analytics"])
    p_graph.add_argument("--path")
    p_graph.add_argument("--path-b")
    p_graph.add_argument("--edges", default="")
    p_graph.add_argument("--hops", type=int, default=2)
    p_graph.add_argument("--limit", type=int, default=25)
    p_graph.add_argument("--date")
    p_graph.add_argument("--top", type=int, default=10)
    _add_shared_flags(p_graph)

    args = parser.parse_args(argv)
    root = args.root.resolve()
    roles = {r.strip() for r in args.roles.split(",") if r.strip()}
    if not roles:
        print("egress: --roles must include at least one role", file=sys.stderr)
        return 2

    try:
        if args.command == "read":
            ok, payload = egress_read(
                root,
                args.path,
                args.tenant,
                roles,
                cost_usd=args.cost_usd,
                high_stakes=args.high_stakes,
                false_positive_override=args.false_positive_override,
                override_reason=args.override_reason,
                emit_attestation=args.attest,
            )
            if args.json:
                print(json.dumps(payload, indent=2))
            else:
                print(payload["wrapped"] if ok else payload["error"])
            return 0 if ok else 1

        if args.command == "search":
            res = egress_search(
                root,
                args.query,
                args.tenant,
                roles,
                mode=args.mode,
                limit=args.limit,
                cost_usd=args.cost_usd,
                high_stakes=args.high_stakes,
                false_positive_override=args.false_positive_override,
                override_reason=args.override_reason,
                emit_attestation=args.attest,
            )
            if args.json:
                print(json.dumps(res, indent=2))
            else:
                print(
                    f"egress search ({res['mode']}, tenant={res['tenant']}): "
                    f"{res['returned']} hit(s), {res['redacted_by_rbac']} redacted by RBAC, "
                    f"{res['consensus_blocked']} blocked by consensus"
                )
                for hit in res["hits"]:
                    print(hit["wrapped_snippet"])
            return 0

        if args.command == "graph":
            res = egress_graph(
                root,
                args.graph_cmd,
                args.tenant,
                roles,
                path=args.path,
                path_b=args.path_b,
                edges=args.edges,
                hops=args.hops,
                limit=args.limit,
                iso_date=args.date,
                top=args.top,
                cost_usd=args.cost_usd,
                high_stakes=args.high_stakes,
                false_positive_override=args.false_positive_override,
                override_reason=args.override_reason,
                emit_attestation=args.attest,
            )
            if args.json:
                print(json.dumps(res, indent=2))
            else:
                print(res["wrapped"])
            return 0
    except PermissionError as exc:
        print(f"egress: {exc}", file=sys.stderr)
        return 1
    except (ValueError, LookupError, Neo4jError) as exc:
        print(f"egress: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
