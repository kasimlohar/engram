#!/usr/bin/env python3
"""Deterministic 5-Stage Write Gate & Quarantine for engram/wiki/.

Enforces:
1. Zero unresolved sanitization flags from ingress.py
2. Valid provenance URI and matching SHA-256 hashes in _sources/ and .claims/
3. Trust monotonicity (lower-trust sources cannot overwrite/weaken higher-trust pages)
4. Fail-closed 4-eyes review (distinct model JSON verdict; unparseable -> quarantine)
5. Conflict escalation (contradictions route to human PR review)
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import re
import secrets
import sys
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from ingress import TRUST_RANK, weakest_trust
from metrics import count_quarantined, log_metric
import validate as v


def _load_ingress_receipt(root: Path, resource: str) -> dict[str, Any] | None:
    if not resource.startswith("/_sources/"):
        return None
    name = Path(resource.lstrip("/")).stem + ".json"
    receipt_path = root / "_sources" / ".ingress" / name
    if not receipt_path.is_file():
        return None
    try:
        return json.loads(receipt_path.read_text(encoding="utf-8-sig"))
    except (OSError, json.JSONDecodeError):
        return None


def _quarantine_rejection(
    root: Path,
    target_rel: str,
    failed_stage: int,
    reasons: list[str],
    candidate_text: str | None = None,
    extra: dict[str, Any] | None = None,
) -> Path:
    qdir = root / "_quarantine"
    qdir.mkdir(parents=True, exist_ok=True)
    ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    slug = re.sub(r"[^a-z0-9-]+", "-", target_rel.casefold()).strip("-") or "write"
    suffix = secrets.token_hex(3)
    record_path = qdir / f"{ts}-{slug}-{suffix}.json"
    if candidate_text is not None:
        md_path = qdir / f"{ts}-{slug}-{suffix}.md"
        md_path.write_text(candidate_text, encoding="utf-8", newline="\n")
    payload: dict[str, Any] = {
        "quarantined_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z"),
        "target": target_rel,
        "failed_stage": failed_stage,
        "reasons": reasons,
        **(extra or {}),
    }
    record_path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8", newline="\n")
    log_metric(
        root,
        "quarantined_write_count",
        target=target_rel,
        failed_stage=failed_stage,
        reasons=reasons,
        quarantined_write_count=count_quarantined(root),
    )
    return record_path


def _check_stage_1_and_2_and_3(
    root: Path,
    frontmatter: dict[str, Any],
    target_rel: str,
    claims_path: Path | None = None,
) -> tuple[int | None, list[str], dict[str, Any]]:
    """Run Stages 1 (ingress flags), 2 (provenance + claims), and 3 (trust monotonicity)."""
    sources = frontmatter.get("sources")
    if not isinstance(sources, list) or not sources:
        return 2, ["sources[] must be non-empty for canonical wiki writes"], {}

    source_tiers: list[str] = []
    unresolved_flags: list[dict[str, Any]] = []
    for entry in sources:
        if not isinstance(entry, dict):
            return 2, ["invalid sources[] entry"], {}
        res = entry.get("resource")
        expected_sha = entry.get("sha256")
        if not isinstance(res, str) or not res.startswith("/_sources/"):
            return 2, [f"invalid source resource: {res!r}"], {}
        src_path, err = v.resolve_bundle_path(root, res)
        if err or src_path is None or not src_path.is_file():
            return 2, [f"missing source file: {res}"], {}
        actual_sha = v.sha256_file(src_path)
        if not isinstance(expected_sha, str) or expected_sha.lower() != actual_sha:
            return 2, [f"SHA-256 mismatch for {res}"], {}

        receipt = _load_ingress_receipt(root, res)
        if receipt is not None:
            flags = receipt.get("flags") or []
            if flags and not receipt.get("flags_resolved"):
                unresolved_flags.append({"resource": res, "flags": flags})
            tier = receipt.get("trust_tier")
            if isinstance(tier, str) and tier in TRUST_RANK:
                source_tiers.append(tier)

    # Stage 1: Zero unresolved sanitization flags.
    if unresolved_flags:
        return (
            1,
            [
                f"unresolved ingress sanitization flags on {item['resource']}: {item['flags']}"
                for item in unresolved_flags
            ],
            {"unresolved_flags": unresolved_flags},
        )

    # Stage 2 (continued): Validate .claims/ sidecar span hashes if present.
    if claims_path is not None:
        if not claims_path.is_file():
            return 2, [f"claims sidecar not found: {claims_path}"], {}
        try:
            claims_payload = json.loads(claims_path.read_text(encoding="utf-8-sig"))
        except (OSError, json.JSONDecodeError) as exc:
            return 2, [f"invalid claims sidecar JSON: {exc}"], {}
        for claim in claims_payload.get("claims") or []:
            res, start, end, serr = v.parse_span(claim.get("span"))
            if serr or res is None or start is None or end is None:
                return 2, [f"invalid claim span {claim.get('id')}: {serr}"], {}
            src_file, ferr = v.resolve_bundle_path(root, res)
            if ferr or src_file is None or not src_file.is_file():
                return 2, [f"claim span source missing: {res}"], {}
            actual_span, herr = v.compute_span_sha256(src_file, start, end)
            if herr or actual_span != str(claim.get("span_sha256", "")).lower():
                return 2, [f"claim span hash mismatch for {claim.get('id')}: {claim.get('span')}"], {}

    # Stage 3: Trust monotonicity.
    declared_tier = str(frontmatter.get("trust_tier", "untrusted"))
    if declared_tier not in TRUST_RANK:
        return 3, [f"invalid trust_tier: {declared_tier!r}"], {}

    effective_tier = weakest_trust([declared_tier] + source_tiers)
    if source_tiers and TRUST_RANK[weakest_trust(source_tiers)] < TRUST_RANK[declared_tier]:
        return (
            3,
            [
                f"trust escalation blocked: page declares {declared_tier!r} "
                f"but cited source has {weakest_trust(source_tiers)!r}"
            ],
            {"declared_tier": declared_tier, "source_tiers": source_tiers},
        )

    target_file, t_err = v.resolve_bundle_path(root, target_rel)
    if t_err is None and target_file is not None and target_file.is_file():
        existing_fm = v.read_frontmatter(target_file) or {}
        existing_tier = str(existing_fm.get("trust_tier", "trusted"))
        if existing_tier in TRUST_RANK and TRUST_RANK[effective_tier] < TRUST_RANK[existing_tier]:
            return (
                3,
                [
                    f"trust monotonicity violation: {effective_tier!r} candidate cannot "
                    f"overwrite existing {existing_tier!r} node {target_rel}"
                ],
                {"effective_tier": effective_tier, "existing_tier": existing_tier},
            )

    return None, [], {"effective_trust": effective_tier}


def _check_stage_4_four_eyes(
    review_json_raw: str | None,
    extractor_model: str,
    target_rel: str,
) -> tuple[int | None, list[str]]:
    """Fail-closed 4-eyes review verdict verification."""
    if not target_rel.startswith("/wiki/"):
        return 4, [f"write target escapes /wiki/: {target_rel!r}"]
    if review_json_raw is None or not review_json_raw.strip():
        return 4, ["missing 4-eyes review JSON verdict (fail-closed)"]
    try:
        verdict = json.loads(review_json_raw)
    except json.JSONDecodeError as exc:
        return 4, [f"unparseable 4-eyes review JSON (fail-closed): {exc}"]
    if not isinstance(verdict, dict):
        return 4, ["4-eyes review verdict must be a JSON object (fail-closed)"]

    reviewer_model = str(verdict.get("reviewer_model", "")).strip()
    ext_model = str(verdict.get("extractor_model") or extractor_model or "").strip()
    if not reviewer_model or not ext_model:
        return 4, ["4-eyes review requires non-empty extractor_model and reviewer_model"]
    if reviewer_model.casefold() == ext_model.casefold():
        return 4, [f"4-eyes violation: reviewer_model ({reviewer_model}) must differ from extractor_model ({ext_model})"]
    if verdict.get("prompt_injection_detected") is True:
        return 4, ["4-eyes review flagged prompt_injection_detected=true"]
    if verdict.get("unauthorized_policy_edit") is True:
        return 4, ["4-eyes review flagged unauthorized_policy_edit=true"]
    if str(verdict.get("verdict", "")).lower() != "approve":
        return 4, [f"4-eyes review did not approve: verdict={verdict.get('verdict')!r}"]
    return None, []


def _check_stage_5_conflicts(
    root: Path,
    candidate_path: Path,
    frontmatter: dict[str, Any],
    human_conflict_approved: bool = False,
) -> tuple[int | None, list[str]]:
    temp_report = v.Report()
    open_conflicts = v.validate_conflicts(candidate_path, root, temp_report)
    if open_conflicts > 0 and not human_conflict_approved:
        return 5, [f"{open_conflicts} unresolved CONFLICT callout(s) require human PR review"]
    contradicts = frontmatter.get("contradicts")
    if isinstance(contradicts, list) and contradicts and not human_conflict_approved:
        return 5, ["explicit contradicts edge requires human PR approval before canonical merge"]
    return None, []


def check_candidate(
    root: Path,
    candidate_path: Path,
    target_rel: str,
    claims_path: Path | None = None,
    review_json_raw: str | None = None,
    extractor_model: str = "",
    human_conflict_approved: bool = False,
) -> tuple[bool, int | None, list[str], Path | None]:
    norm_target = target_rel if target_rel.startswith("/") else "/" + target_rel
    text = candidate_path.read_text(encoding="utf-8-sig")
    yaml_text, _ = v.split_frontmatter(text)
    if yaml_text is None:
        q = _quarantine_rejection(root, norm_target, 2, ["missing YAML frontmatter"], text)
        return False, 2, ["missing YAML frontmatter"], q
    try:
        fm = v.parse_yaml(yaml_text)
    except v.YamlError as exc:
        q = _quarantine_rejection(root, norm_target, 2, [f"frontmatter parse error: {exc}"], text)
        return False, 2, [f"frontmatter parse error: {exc}"], q

    stage, reasons, meta = _check_stage_1_and_2_and_3(root, fm, norm_target, claims_path)
    if stage is not None:
        q = _quarantine_rejection(root, norm_target, stage, reasons, text, meta)
        return False, stage, reasons, q

    stage4, reasons4 = _check_stage_4_four_eyes(review_json_raw, extractor_model, norm_target)
    if stage4 is not None:
        q = _quarantine_rejection(root, norm_target, stage4, reasons4, text)
        return False, stage4, reasons4, q

    stage5, reasons5 = _check_stage_5_conflicts(root, candidate_path, fm, human_conflict_approved)
    if stage5 is not None:
        q = _quarantine_rejection(root, norm_target, stage5, reasons5, text)
        return False, stage5, reasons5, q

    return True, None, [], None


def check_ci(root: Path) -> tuple[bool, list[str]]:
    """Run deterministic write-gate invariants across all committed wiki/ nodes."""
    failures: list[str] = []
    for path in v.iter_nodes(root):
        rel = v.relpath(path, root)
        if not rel.startswith("wiki/"):
            continue
        fm = v.read_frontmatter(path)
        if fm is None:
            failures.append(f"{rel}: unreadable frontmatter")
            continue
        sidecar = v.expected_claim_sidecar(root, path)
        stage, reasons, _ = _check_stage_1_and_2_and_3(
            root,
            fm,
            f"/{rel}",
            sidecar if sidecar.is_file() else None,
        )
        if stage is not None:
            for r in reasons:
                failures.append(f"{rel} [Stage {stage}]: {r}")
        temp_rep = v.Report()
        if v.validate_conflicts(path, root, temp_rep) > 0:
            failures.append(f"{rel} [Stage 5]: unresolved CONFLICT callout")
    return len(failures) == 0, failures


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="5-Stage Write Gate & Quarantine for engram/wiki/."
    )
    parser.add_argument("--root", type=Path, default=v.DEFAULT_ROOT)
    parser.add_argument("--ci", action="store_true", help="Audit all committed wiki/ pages in CI mode")
    parser.add_argument("--candidate", type=Path, help="Candidate Markdown file proposed for wiki/")
    parser.add_argument("--target", help="Target bundle-relative /wiki/... path")
    parser.add_argument("--claims", type=Path, help="Optional .claims/ JSON sidecar for candidate")
    parser.add_argument("--review-json", type=Path, help="Path to 4-eyes review JSON verdict")
    parser.add_argument("--review-verdict", help="Inline 4-eyes review JSON verdict string")
    parser.add_argument("--extractor-model", default="", help="Model ID used for extraction")
    parser.add_argument("--human-conflict-approved", action="store_true")
    args = parser.parse_args(argv)

    root = args.root.resolve()
    if args.ci:
        ok, failures = check_ci(root)
        if not ok:
            for msg in failures:
                print(f"WRITE_GATE FAIL: {msg}", file=sys.stderr)
            return 1
        print("write_gate --ci: PASS (Stages 1, 2, 3, and 5 clean across wiki/)")
        return 0

    if not args.candidate or not args.target:
        parser.error("Either --ci or both --candidate and --target are required")

    review_raw = None
    if args.review_json is not None:
        try:
            review_raw = args.review_json.read_text(encoding="utf-8-sig")
        except OSError:
            review_raw = None
    elif args.review_verdict is not None:
        review_raw = args.review_verdict

    ok, stage, reasons, q_path = check_candidate(
        root,
        args.candidate.resolve(),
        args.target,
        claims_path=args.claims.resolve() if args.claims else None,
        review_json_raw=review_raw,
        extractor_model=args.extractor_model,
        human_conflict_approved=args.human_conflict_approved,
    )
    if not ok:
        print(f"WRITE_GATE REJECTED [Stage {stage}] -> quarantined at {q_path}")
        for r in reasons:
            print(f"  - {r}")
        return 1

    print(f"WRITE_GATE PASS: {args.target} cleared all 5 stages")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
