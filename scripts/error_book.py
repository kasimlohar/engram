#!/usr/bin/env python3
"""Five-Stage Error Book (Discover -> Attribute -> Constrain -> Inject -> Verify & Close).

Implements closed-loop self-correction over engram/_errors/error_book.yaml:
1. Discover: log deterministic failures separately from factual/extraction errors.
2. Attribute: group recurring issues by normalized root_cause and category.
3. Constrain: promote recurring root causes into short, scoped temporary rules.
4. Inject: emit active constraints for ingestion/consolidation prompts.
5. Verify & Close: retire constraints automatically after N consecutive clean runs.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import sys
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from metrics import log_metric
import validate as v

CATEGORIES = ("deterministic", "factual_extraction")
SCOPES = ("ingestion", "consolidation", "all")
STATUSES = ("discovered", "attributed", "constrained", "active", "closed")
ROOT_CAUSE_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{1,63}$")


def _utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def default_book_path(root: Path) -> Path:
    return root / "_errors" / "error_book.yaml"


def _yaml_scalar(value: Any) -> str:
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        return str(value)
    return json.dumps(str(value), ensure_ascii=False)


def dump_error_book(data: dict[str, Any]) -> str:
    """Serialize error_book data in clean YAML compatible with validate.parse_yaml."""
    cfg = data.get("config") or {}
    lines = [
        f"version: {int(data.get('version', 1))}",
        "config:",
        f"  recurrence_threshold: {int(cfg.get('recurrence_threshold', 2))}",
        f"  default_clean_runs_to_close: {int(cfg.get('default_clean_runs_to_close', 3))}",
        f"  max_active_constraints: {int(cfg.get('max_active_constraints', 12))}",
    ]
    entries = data.get("entries") or []
    if not entries:
        lines.append("entries: []")
        return "\n".join(lines) + "\n"

    lines.append("entries:")
    scalar_keys = (
        "category",
        "root_cause",
        "summary",
        "scope",
        "status",
        "occurrences",
        "clean_streak",
        "verify_target_runs",
        "constraint",
        "discovered_at",
        "last_seen_at",
        "closed_at",
        "retirement_reason",
    )
    for entry in entries:
        lines.append(f"  - id: {_yaml_scalar(entry.get('id', 'ERR-0000'))}")
        for key in scalar_keys:
            if key in entry and entry[key] is not None:
                val = entry[key]
                if key in ("category", "scope", "status") and isinstance(val, str):
                    lines.append(f"    {key}: {val}")
                else:
                    lines.append(f"    {key}: {_yaml_scalar(val)}")
            elif key in ("constraint", "closed_at", "retirement_reason"):
                lines.append(f"    {key}: null")
        ev = entry.get("evidence") or []
        if not ev:
            lines.append("    evidence: []")
        else:
            lines.append("    evidence:")
            for item in ev:
                lines.append(f"      - {_yaml_scalar(item)}")
    return "\n".join(lines) + "\n"


def load_error_book(root: Path, book_path: Path | None = None) -> dict[str, Any]:
    path = book_path or default_book_path(root)
    if not path.is_file():
        return {
            "version": 1,
            "config": {
                "recurrence_threshold": 2,
                "default_clean_runs_to_close": 3,
                "max_active_constraints": 12,
            },
            "entries": [],
        }
    parsed = v.parse_yaml(path.read_text(encoding="utf-8-sig"))
    cfg = parsed.get("config")
    if not isinstance(cfg, dict):
        cfg = {}
    entries = parsed.get("entries")
    if not isinstance(entries, list):
        entries = []
    return {
        "version": int(parsed.get("version", 1)),
        "config": {
            "recurrence_threshold": int(cfg.get("recurrence_threshold", 2)),
            "default_clean_runs_to_close": int(cfg.get("default_clean_runs_to_close", 3)),
            "max_active_constraints": int(cfg.get("max_active_constraints", 12)),
        },
        "entries": entries,
    }


def save_error_book(root: Path, data: dict[str, Any], book_path: Path | None = None) -> Path:
    path = book_path or default_book_path(root)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(dump_error_book(data), encoding="utf-8", newline="\n")
    return path


def _normalize_root_cause(text: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "_", text.strip().casefold()).strip("_")
    return slug[:63] or "unspecified_error"


def _next_id(entries: list[dict[str, Any]]) -> str:
    max_num = 0
    for entry in entries:
        m = re.match(r"^ERR-(\d+)$", str(entry.get("id", "")))
        if m:
            max_num = max(max_num, int(m.group(1)))
    return f"ERR-{max_num + 1:04d}"


def discover_error(
    root: Path,
    category: str,
    root_cause: str,
    summary: str,
    scope: str = "consolidation",
    evidence: str | None = None,
    constraint_hint: str | None = None,
    book_path: Path | None = None,
) -> dict[str, Any]:
    if category not in CATEGORIES:
        raise ValueError(f"category must be one of {CATEGORIES}: {category!r}")
    if scope not in SCOPES:
        raise ValueError(f"scope must be one of {SCOPES}: {scope!r}")

    data = load_error_book(root, book_path)
    cfg = data["config"]
    entries: list[dict[str, Any]] = data["entries"]
    norm_cause = _normalize_root_cause(root_cause)
    now = _utc_now()

    target: dict[str, Any] | None = None
    for entry in entries:
        if entry.get("root_cause") == norm_cause and entry.get("category") == category:
            target = entry
            break

    if target is None:
        target = {
            "id": _next_id(entries),
            "category": category,
            "root_cause": norm_cause,
            "summary": summary.strip(),
            "scope": scope,
            "status": "discovered",
            "occurrences": 1,
            "clean_streak": 0,
            "verify_target_runs": int(cfg["default_clean_runs_to_close"]),
            "constraint": None,
            "discovered_at": now,
            "last_seen_at": now,
            "closed_at": None,
            "retirement_reason": None,
            "evidence": [evidence] if evidence else [],
        }
        entries.append(target)
    else:
        target["occurrences"] = int(target.get("occurrences", 0)) + 1
        target["clean_streak"] = 0
        target["last_seen_at"] = now
        if summary.strip():
            target["summary"] = summary.strip()
        if evidence:
            ev = list(target.get("evidence") or [])
            if evidence not in ev:
                ev.append(evidence)
            target["evidence"] = ev[-10:]
        if target.get("status") == "closed":
            target["closed_at"] = None
            target["retirement_reason"] = None
            target["status"] = "active" if target.get("constraint") else "attributed"
        elif target.get("status") == "discovered":
            target["status"] = "attributed"

    if target["occurrences"] >= int(cfg["recurrence_threshold"]) and not target.get("constraint"):
        auto_constraint = (constraint_hint or f"Guard against {norm_cause}: {summary.strip()}").strip()
        if len(auto_constraint) > 160:
            auto_constraint = auto_constraint[:157] + "..."
        target["constraint"] = auto_constraint
        target["status"] = "constrained"

    save_error_book(root, data, book_path)
    log_metric(
        root,
        "error_book_event",
        stage="discover",
        error_id=target["id"],
        category=category,
        root_cause=norm_cause,
        occurrences=target["occurrences"],
        status=target["status"],
    )
    return target


def attribute_and_constrain(
    root: Path,
    error_id: str | None = None,
    root_cause: str | None = None,
    constraint: str | None = None,
    scope: str | None = None,
    verify_target_runs: int | None = None,
    force: bool = False,
    book_path: Path | None = None,
) -> list[dict[str, Any]]:
    data = load_error_book(root, book_path)
    cfg = data["config"]
    entries: list[dict[str, Any]] = data["entries"]
    threshold = int(cfg["recurrence_threshold"])
    max_active = int(cfg["max_active_constraints"])

    active_count = sum(1 for e in entries if e.get("status") == "active")
    updated: list[dict[str, Any]] = []

    for entry in entries:
        if error_id and entry.get("id") != error_id:
            continue
        if root_cause and entry.get("root_cause") != _normalize_root_cause(root_cause):
            continue
        if entry.get("status") == "closed" and not (error_id or force):
            continue

        occ = int(entry.get("occurrences", 1))
        if not force and occ < threshold and entry.get("status") not in ("constrained", "active"):
            continue

        if active_count >= max_active and entry.get("status") != "active":
            raise ValueError(
                f"max_active_constraints={max_active} reached; verify & close existing rules before activating new ones"
            )

        if scope:
            if scope not in SCOPES:
                raise ValueError(f"invalid scope: {scope!r}")
            entry["scope"] = scope
        if verify_target_runs is not None:
            if verify_target_runs < 1:
                raise ValueError("verify_target_runs must be >= 1")
            entry["verify_target_runs"] = int(verify_target_runs)
        if constraint:
            c_text = constraint.strip()
            if len(c_text) > 160:
                c_text = c_text[:157] + "..."
            entry["constraint"] = c_text
        elif not entry.get("constraint"):
            c_text = f"Prevent {entry.get('root_cause')}: {entry.get('summary', '')}".strip()
            entry["constraint"] = c_text[:157] + "..." if len(c_text) > 160 else c_text

        was_active = entry.get("status") == "active"
        entry["status"] = "active"
        entry["clean_streak"] = 0
        entry["closed_at"] = None
        entry["retirement_reason"] = None
        if not was_active:
            active_count += 1
        updated.append(entry)

    save_error_book(root, data, book_path)
    for entry in updated:
        log_metric(
            root,
            "error_book_event",
            stage="constrain",
            error_id=entry["id"],
            category=entry["category"],
            scope=entry["scope"],
            status=entry["status"],
        )
    return updated


def active_constraints(
    root: Path,
    scope: str = "all",
    book_path: Path | None = None,
) -> list[dict[str, Any]]:
    if scope not in SCOPES:
        raise ValueError(f"scope must be one of {SCOPES}: {scope!r}")
    data = load_error_book(root, book_path)
    out: list[dict[str, Any]] = []
    for entry in data["entries"]:
        if entry.get("status") not in ("active", "constrained"):
            continue
        if not entry.get("constraint"):
            continue
        e_scope = entry.get("scope", "all")
        if scope == "all" or e_scope == "all" or e_scope == scope:
            out.append(entry)
    return out


def format_injected_prompt(constraints: list[dict[str, Any]], scope: str) -> str:
    if not constraints:
        return ""
    lines = [
        f"<<<ERROR_BOOK_CONSTRAINTS scope={scope} count={len(constraints)}>>>",
    ]
    for item in constraints:
        lines.append(
            f"- [{item['id']} | {item['category']} | streak {item.get('clean_streak', 0)}/{item.get('verify_target_runs', 3)}] "
            f"{item['constraint']}"
        )
    lines.append("<<<END_ERROR_BOOK_CONSTRAINTS>>>")
    return "\n".join(lines)


def verify_and_close(
    root: Path,
    scope: str = "all",
    failed_causes: set[str] | None = None,
    book_path: Path | None = None,
) -> dict[str, Any]:
    if scope not in SCOPES:
        raise ValueError(f"scope must be one of {SCOPES}: {scope!r}")
    data = load_error_book(root, book_path)
    failed = {_normalize_root_cause(c) for c in (failed_causes or set())}
    now = _utc_now()
    progressed: list[str] = []
    closed: list[str] = []
    reset: list[str] = []

    for entry in data["entries"]:
        if entry.get("status") not in ("active", "constrained"):
            continue
        e_scope = entry.get("scope", "all")
        if scope != "all" and e_scope not in (scope, "all"):
            continue

        if entry.get("root_cause") in failed:
            entry["clean_streak"] = 0
            entry["last_seen_at"] = now
            reset.append(str(entry["id"]))
            continue

        entry["status"] = "active"
        entry["clean_streak"] = int(entry.get("clean_streak", 0)) + 1
        target_runs = int(entry.get("verify_target_runs") or data["config"]["default_clean_runs_to_close"])
        if entry["clean_streak"] >= target_runs:
            entry["status"] = "closed"
            entry["closed_at"] = now
            entry["retirement_reason"] = f"Validated clean across {target_runs} consecutive {scope} run(s)"
            closed.append(str(entry["id"]))
        else:
            progressed.append(str(entry["id"]))

    save_error_book(root, data, book_path)
    log_metric(
        root,
        "error_book_event",
        stage="verify_and_close",
        scope=scope,
        progressed=progressed,
        closed=closed,
        reset=reset,
    )
    return {"scope": scope, "progressed": progressed, "closed": closed, "reset": reset}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Five-stage Error Book (Discover -> Attribute -> Constrain -> Inject -> Verify & Close)."
    )
    parser.add_argument("--root", type=Path, default=v.DEFAULT_ROOT)
    parser.add_argument("--book", type=Path, default=None, help="Override path to error_book.yaml")
    sub = parser.add_subparsers(dest="command", required=True)

    p_disc = sub.add_parser("discover", help="Discover and record a failure event")
    p_disc.add_argument("--category", choices=CATEGORIES, required=True)
    p_disc.add_argument("--root-cause", required=True)
    p_disc.add_argument("--summary", required=True)
    p_disc.add_argument("--scope", choices=SCOPES, default="consolidation")
    p_disc.add_argument("--evidence")
    p_disc.add_argument("--constraint-hint")
    p_disc.add_argument("--json", action="store_true")

    p_attr = sub.add_parser("constrain", help="Attribute & promote recurring failure to active prompt constraint")
    p_attr.add_argument("--id", dest="error_id")
    p_attr.add_argument("--root-cause")
    p_attr.add_argument("--constraint")
    p_attr.add_argument("--scope", choices=SCOPES)
    p_attr.add_argument("--verify-runs", type=int)
    p_attr.add_argument("--force", action="store_true")
    p_attr.add_argument("--json", action="store_true")

    p_inj = sub.add_parser("inject", help="Emit active scoped temporary constraints for prompt injection")
    p_inj.add_argument("--scope", choices=SCOPES, default="all")
    p_inj.add_argument("--json", action="store_true")

    p_ver = sub.add_parser("verify", help="Advance clean-run streaks and auto-close verified constraints")
    p_ver.add_argument("--scope", choices=SCOPES, default="all")
    p_ver.add_argument("--failed-causes", default="", help="Comma-separated root causes observed failing")
    p_ver.add_argument("--json", action="store_true")

    p_stat = sub.add_parser("status", help="Inspect Error Book entries by category and lifecycle status")
    p_stat.add_argument("--json", action="store_true")

    args = parser.parse_args(argv)
    root = args.root.resolve()
    book_path = args.book.resolve() if args.book else None

    if args.command == "discover":
        entry = discover_error(
            root,
            args.category,
            args.root_cause,
            args.summary,
            scope=args.scope,
            evidence=args.evidence,
            constraint_hint=args.constraint_hint,
            book_path=book_path,
        )
        print(json.dumps(entry, indent=2) if args.json else f"{entry['id']} ({entry['category']}, {entry['status']}, occurrences={entry['occurrences']}): {entry['root_cause']}")
        return 0

    if args.command == "constrain":
        updated = attribute_and_constrain(
            root,
            error_id=args.error_id,
            root_cause=args.root_cause,
            constraint=args.constraint,
            scope=args.scope,
            verify_target_runs=args.verify_runs,
            force=args.force,
            book_path=book_path,
        )
        if args.json:
            print(json.dumps(updated, indent=2))
        else:
            print(f"error_book: activated/updated {len(updated)} constraint(s)")
            for item in updated:
                print(f"  {item['id']} [{item['scope']}]: {item['constraint']}")
        return 0

    if args.command == "inject":
        items = active_constraints(root, scope=args.scope, book_path=book_path)
        if args.json:
            print(json.dumps({"scope": args.scope, "constraints": items}, indent=2))
        else:
            rendered = format_injected_prompt(items, args.scope)
            print(rendered if rendered else f"error_book: 0 active constraints for scope={args.scope}")
        return 0

    if args.command == "verify":
        failed = {c.strip() for c in args.failed_causes.split(",") if c.strip()}
        res = verify_and_close(root, scope=args.scope, failed_causes=failed, book_path=book_path)
        if args.json:
            print(json.dumps(res, indent=2))
        else:
            print(
                f"error_book verify ({args.scope}): progressed={res['progressed']} "
                f"closed={res['closed']} reset={res['reset']}"
            )
        return 0

    if args.command == "status":
        data = load_error_book(root, book_path)
        entries = data["entries"]
        if args.json:
            print(json.dumps(data, indent=2))
        else:
            active = [e for e in entries if e.get("status") != "closed"]
            closed = [e for e in entries if e.get("status") == "closed"]
            print(f"error_book: {len(entries)} total ({len(active)} open/active, {len(closed)} closed)")
            for e in entries:
                print(
                    f"  {e['id']} [{e['category']}] {e['root_cause']} "
                    f"status={e['status']} occ={e.get('occurrences', 0)} "
                    f"streak={e.get('clean_streak', 0)}/{e.get('verify_target_runs', 3)}"
                )
        return 0

    return 0


if __name__ == "__main__":
    raise SystemExit(main())