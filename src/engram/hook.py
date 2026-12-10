"""Unified cross-platform hook handler (`engram hook <claude|antigravity|opencode>`)."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from typing import Any

from . import validate as v

PLATFORMS = ("claude", "antigravity", "opencode")
EVENTS = ("pre-write", "post-write", "compact")
IMMUTABLE_ZONES = ("_sources", "_archive")
VALIDATABLE_ZONES = ("wiki", "research")

COMPACT_REMINDER = (
    "Memory reminder: durable decisions, provenance, and cross-source synthesis live in `engram/` — load the `engram` skill before architectural choices or multi-source lookups.\n"
    "Never mirror fast-changing source code into `engram/`, and never modify immutable files under `engram/_sources/` or `engram/_archive/`."
)


def _read_stdin_json() -> dict[str, Any]:
    if sys.stdin is None or sys.stdin.isatty():
        return {}
    raw = sys.stdin.read().strip()
    if not raw:
        return {}
    try:
        parsed = json.loads(raw)
        return parsed if isinstance(parsed, dict) else {}
    except json.JSONDecodeError:
        return {}


def _infer_event(payload: dict[str, Any], explicit_event: str | None) -> str:
    if explicit_event is not None:
        return explicit_event
    raw_name = str(
        payload.get("hook_event_name")
        or payload.get("hookEventName")
        or payload.get("event")
        or ""
    ).strip()
    lowered = raw_name.casefold()
    if lowered in ("pretooluse", "tool.execute.before", "pre-write"):
        return "pre-write"
    if lowered in ("posttooluse", "tool.execute.after", "post-write"):
        return "post-write"
    if lowered in ("sessionstart", "compact"):
        return "compact"
    return "pre-write"


def _extract_target_path(payload: dict[str, Any]) -> str | None:
    containers: list[dict[str, Any]] = [payload]
    for key in ("tool_input", "args", "input"):
        val = payload.get(key)
        if isinstance(val, dict):
            containers.insert(0, val)
    tool_call = payload.get("toolCall")
    if isinstance(tool_call, dict) and isinstance(tool_call.get("args"), dict):
        containers.insert(0, tool_call["args"])

    path_keys = ("file_path", "filePath", "TargetFile", "target_file", "Path", "path")
    for container in containers:
        for pk in path_keys:
            val = container.get(pk)
            if isinstance(val, str) and val.strip():
                return val.strip()
    return None


def _resolve_target(raw_path: str, payload: dict[str, Any]) -> Path:
    candidate = Path(raw_path)
    if candidate.is_absolute():
        return candidate.resolve()
    cwd_raw = payload.get("cwd")
    base = Path(cwd_raw).resolve() if isinstance(cwd_raw, str) and cwd_raw.strip() else Path.cwd().resolve()
    return (base / candidate).resolve()


def _classify_vault_path(
    target: Path,
    raw_path: str,
    explicit_root: Path | None,
) -> tuple[str | None, Path | None]:
    """Return (zone, vault_root) if target is inside a vault, else (None, None).

    Zones: '_sources', '_archive', 'wiki', 'research', or 'other'.
    Uses fast-path string/part checks so unrelated codebase edits exit 0 immediately.
    """
    if explicit_root is not None:
        resolved_root = explicit_root.resolve()
        try:
            rel_parts = target.relative_to(resolved_root).parts
            if rel_parts:
                top = rel_parts[0]
                if top in IMMUTABLE_ZONES or top in VALIDATABLE_ZONES:
                    return top, resolved_root
            return "other", resolved_root
        except ValueError:
            return None, None

    # Check explicit 'engram/<zone>/' pattern in normalized raw or resolved parts.
    norm_parts = target.parts
    for idx, part in enumerate(norm_parts[:-1]):
        if part == "engram":
            nxt = norm_parts[idx + 1]
            if nxt in IMMUTABLE_ZONES or nxt in VALIDATABLE_ZONES:
                return nxt, Path(*norm_parts[: idx + 1])

    raw_norm = raw_path.replace("\\", "/").lstrip("./")
    for zone in IMMUTABLE_ZONES + VALIDATABLE_ZONES:
        marker = f"engram/{zone}/"
        if raw_norm.startswith(marker) or f"/{marker}" in raw_norm:
            # Find vault root in resolved path if present, else infer from cwd
            for idx, part in enumerate(norm_parts):
                if part == zone and idx > 0 and norm_parts[idx - 1] == "engram":
                    return zone, Path(*norm_parts[:idx])
            return zone, Path.cwd() / "engram"

    # Also recognize standalone vaults where an ancestor has schema/engram.yaml
    for parent in target.parents:
        if (parent / "schema" / "engram.yaml").is_file() and (
            (parent / "wiki").is_dir() or (parent / "_sources").is_dir()
        ):
            rel_parts = target.relative_to(parent).parts
            if rel_parts and (rel_parts[0] in IMMUTABLE_ZONES or rel_parts[0] in VALIDATABLE_ZONES):
                return rel_parts[0], parent
            return "other", parent

    return None, None


def _emit_pre_write_block(platform: str, reason: str) -> int:
    if platform == "claude":
        print(reason, file=sys.stderr)
        return 2
    if platform == "antigravity":
        print(json.dumps({"decision": "terminate", "errorMessage": reason}))
        return 0
    # opencode
    print(reason, file=sys.stderr)
    return 1


def handle_hook(
    platform: str,
    event: str | None = None,
    payload: dict[str, Any] | None = None,
    explicit_root: Path | None = None,
) -> int:
    data = payload if payload is not None else _read_stdin_json()
    resolved_event = _infer_event(data, event)

    if resolved_event == "compact":
        print(COMPACT_REMINDER)
        return 0

    raw_path = _extract_target_path(data)
    if not raw_path:
        return 0

    target = _resolve_target(raw_path, data)
    zone, vault_root = _classify_vault_path(target, raw_path, explicit_root)
    if zone is None:
        # Fast path: outside vault directory.
        return 0

    if resolved_event == "pre-write":
        if zone in IMMUTABLE_ZONES:
            reason = (
                f"Blocked by engram pre-write guard: `{zone}/` is immutable. "
                "Route external inputs through `engram ingress` and never edit raw sources or archived snapshots directly."
            )
            return _emit_pre_write_block(platform, reason)
        return 0

    if resolved_event == "post-write":
        if zone not in VALIDATABLE_ZONES or target.suffix.lower() != ".md" or not target.is_file():
            return 0
        code, report, summary = v.validate_single_file(target, root=vault_root)
        if code == 0 and not report.warnings:
            return 0

        lines = [
            f"engram validate --file {summary['file']}: "
            f"{len(report.errors)} error(s), {len(report.warnings)} warning(s)"
        ]
        for path, msg in sorted(report.errors)[:8]:
            lines.append(f"ERROR {path}: {msg}")
        for path, msg in sorted(report.warnings)[:4]:
            lines.append(f"WARN  {path}: {msg}")
        diag = "\n".join(lines)
        print(diag, file=sys.stderr)
        if platform == "claude":
            print(
                json.dumps(
                    {
                        "hookSpecificOutput": {
                            "hookEventName": "PostToolUse",
                            "additionalContext": diag,
                        }
                    }
                )
            )
        elif platform == "antigravity":
            print("{}")
        return 0

    return 0


def add_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("platform", choices=PLATFORMS, help="Target coding agent platform")
    parser.add_argument(
        "--event",
        choices=EVENTS,
        default=None,
        help="Hook lifecycle event (inferred from stdin JSON if omitted)",
    )
    parser.add_argument(
        "--root",
        type=Path,
        default=None,
        help="Optional explicit vault root override",
    )


def run(args: argparse.Namespace) -> int:
    return handle_hook(
        args.platform,
        event=args.event,
        explicit_root=args.root,
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Unified cross-platform hook handler for Claude Code, Antigravity, and OpenCode."
    )
    add_arguments(parser)
    return run(parser.parse_args(argv))


if __name__ == "__main__":
    raise SystemExit(main())
