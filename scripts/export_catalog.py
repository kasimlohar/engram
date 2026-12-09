#!/usr/bin/env python3
"""Export verified OKF v0.2 canonical nodes into a portable catalog bundle.

Filters to status == 'stable', non-empty verified[] attestations, and valid
.claims/ sidecar hashes (zero stale claims). Suitable for Cloud Knowledge
Catalog or downstream dynamic-archive RAG ingestion.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
import sys
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from metrics import log_metric
import validate as v


def export_bundle(
    root: Path,
    tenant: str | None = None,
    include_deprecated: bool = False,
) -> dict[str, Any]:
    report = v.Report()
    compiled_schema = v.load_compiled_schema(root)
    now = datetime.now(timezone.utc)
    nodes = list(v.iter_nodes(root))
    v.validate_claims(root, nodes, report)
    if report.errors:
        msgs = "; ".join(f"{p}: {m}" for p, m in report.errors)
        raise ValueError(f"Cannot export catalog with validation/claims errors: {msgs}")

    entries: list[dict[str, Any]] = []
    for path in nodes:
        rel = v.relpath(path, root)
        if not rel.startswith("wiki/"):
            continue
        text = path.read_text(encoding="utf-8-sig")
        yaml_text, body = v.split_frontmatter(text)
        if yaml_text is None:
            continue
        fm = v.parse_yaml(yaml_text)
        if compiled_schema is not None:
            defs = compiled_schema.get("$defs")
            errs = v.validate_json_schema(fm, compiled_schema, defs if isinstance(defs, dict) else {})
            if errs:
                raise ValueError(f"{rel} failed schema validation: {errs[0]}")

        status = fm.get("status")
        if status != "stable" and not (include_deprecated and status == "deprecated"):
            continue
        verified = fm.get("verified")
        if not isinstance(verified, list) or not verified:
            continue
        doc_tenant = str(fm.get("tenant") or "default")
        if tenant is not None and doc_tenant != tenant:
            continue

        sidecar = v.expected_claim_sidecar(root, path)
        claims: list[dict[str, Any]] = []
        if sidecar.is_file():
            claims_data = json.loads(sidecar.read_text(encoding="utf-8-sig"))
            claims = claims_data.get("claims") or []

        edges = [
            {
                "predicate": field,
                "target": target,
                "valid_from": vf,
                "valid_to": vt,
            }
            for field, target, vf, vt in v.iter_frontmatter_edges(fm)
        ]

        entries.append(
            {
                "okf_version": "0.2",
                "path": f"/{rel}",
                "type": fm.get("type"),
                "title": fm.get("title"),
                "status": status,
                "trust_tier": fm.get("trust_tier"),
                "tenant": doc_tenant,
                "acl": fm.get("acl") or [],
                "generated": fm.get("generated"),
                "verified": verified,
                "stale_after": fm.get("stale_after"),
                "valid_from": fm.get("valid_from"),
                "valid_to": fm.get("valid_to"),
                "aliases": fm.get("aliases") or [],
                "sources": fm.get("sources") or [],
                "claims": claims,
                "edges": edges,
                "body_markdown": body.strip(),
            }
        )

    canonical_json = json.dumps(entries, sort_keys=True, ensure_ascii=False)
    bundle_sha256 = hashlib.sha256(canonical_json.encode("utf-8")).hexdigest()
    return {
        "okf_version": "0.2",
        "exported_at": now.replace(microsecond=0).isoformat().replace("+00:00", "Z"),
        "tenant_filter": tenant,
        "entry_count": len(entries),
        "bundle_sha256": bundle_sha256,
        "entries": entries,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Export verified OKF v0.2 nodes as a portable catalog bundle."
    )
    parser.add_argument("--root", type=Path, default=v.DEFAULT_ROOT)
    parser.add_argument("--tenant", default=None, help="Optional tenant filter")
    parser.add_argument("--include-deprecated", action="store_true")
    parser.add_argument("--output", type=Path, help="Output JSON file path")
    parser.add_argument("--dry-run", action="store_true", help="Validate and summarize without writing")
    parser.add_argument("--log-metrics", action="store_true")
    args = parser.parse_args(argv)

    root = args.root.resolve()
    try:
        bundle = export_bundle(
            root,
            tenant=args.tenant,
            include_deprecated=args.include_deprecated,
        )
    except ValueError as exc:
        print(f"export_catalog: {exc}", file=sys.stderr)
        return 1

    if args.log_metrics:
        log_metric(
            root,
            "catalog_export",
            tenant=args.tenant or "all",
            entry_count=bundle["entry_count"],
            bundle_sha256=bundle["bundle_sha256"],
        )

    if args.dry_run:
        print(
            f"export_catalog (dry-run): OKF v{bundle['okf_version']} ready — "
            f"{bundle['entry_count']} verified node(s), bundle_sha256={bundle['bundle_sha256']}"
        )
        return 0

    rendered = json.dumps(bundle, indent=2, ensure_ascii=False) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered, encoding="utf-8", newline="\n")
        print(
            f"export_catalog: wrote {bundle['entry_count']} verified node(s) to "
            f"{args.output} (bundle_sha256={bundle['bundle_sha256']})"
        )
    else:
        sys.stdout.write(rendered)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
