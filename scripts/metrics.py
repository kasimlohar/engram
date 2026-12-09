#!/usr/bin/env python3
"""Append-only operational telemetry logger for engram/metrics.jsonl.

Tracks the four Tier 4 metrics:
- cost_per_ingest (ingress.py)
- query_cost_and_latency (egress.py)
- claim_staleness_rate (validate.py / export_catalog.py)
- quarantined_write_count (write_gate.py)
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def log_metric(root: Path, event: str, **fields: Any) -> Path:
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
    qdir = root / "_quarantine"
    if not qdir.is_dir():
        return 0
    return sum(1 for p in qdir.iterdir() if p.is_file() and p.suffix == ".json")
