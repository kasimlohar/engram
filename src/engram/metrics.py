"""Append-only operational telemetry logger for engram metrics.jsonl."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def log_metric(root: Path, event: str, **fields: Any) -> Path:
    """Append one structured telemetry record to <root>/metrics.jsonl."""
    metrics_path = root / "metrics.jsonl"
    record: dict[str, Any] = {
        "timestamp": utc_now_iso(),
        "event": event,
        **fields,
    }
    with metrics_path.open("a", encoding="utf-8", newline="\n") as handle:
        handle.write(json.dumps(record, sort_keys=False) + "\n")
    return metrics_path


def count_quarantined(root: Path) -> int:
    """Count quarantine event JSON records under _quarantine/."""
    qdir = root / "_quarantine"
    if not qdir.is_dir():
        return 0
    return sum(1 for p in qdir.iterdir() if p.is_file() and p.suffix == ".json")
