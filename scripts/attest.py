#!/usr/bin/env python3
"""OKF v0.2 Runtime Attested Computation receipts for engram (_attestations/).

Keeps per-run runtime execution verification (executor.receipt, attester.resource,
timestamp, and linked canonical node paths) outside static human-reviewed wiki/ prose.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import secrets
import subprocess
import sys
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from metrics import log_metric
import validate as v


def _utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _compute_receipt_digest(payload_without_receipt: dict[str, Any]) -> str:
    canonical = json.dumps(payload_without_receipt, sort_keys=True, ensure_ascii=False)
    return "sha256:" + hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _validate_resource_and_links(
    root: Path,
    attester_resource: str,
    linked_nodes: list[str],
) -> list[str]:
    errors: list[str] = []
    if not isinstance(attester_resource, str) or not attester_resource.strip():
        errors.append("attester.resource must be non-empty")
    elif attester_resource.startswith("/"):
        res_path, err = v.resolve_bundle_path(root, attester_resource)
        if err or res_path is None or not res_path.exists():
            errors.append(f"attester.resource does not exist in bundle: {attester_resource}")

    if not linked_nodes:
        errors.append("linked_nodes must include at least one canonical node path")
    for node_ref in linked_nodes:
        if not isinstance(node_ref, str) or not node_ref.startswith(("/wiki/", "/research/")):
            errors.append(f"linked_nodes entry must start with /wiki/ or /research/: {node_ref!r}")
            continue
        target, err = v.resolve_bundle_path(root, node_ref)
        if err or target is None or not target.is_file():
            errors.append(f"linked canonical node not found: {node_ref}")
    return errors


def create_attestation(
    root: Path,
    executor_id: str,
    command: str,
    attester_id: str,
    attester_resource: str,
    linked_nodes: list[str],
    output_text: str = "",
    args_payload: Any = None,
    exit_code: int = 0,
    tenant: str = "default",
    output_dir: Path | None = None,
    dry_run: bool = False,
) -> tuple[dict[str, Any], Path | None]:
    norm_nodes = sorted({n if n.startswith("/") else "/" + n for n in linked_nodes if n.strip()})
    errors = _validate_resource_and_links(root, attester_resource, norm_nodes)
    if errors:
        raise ValueError("; ".join(errors))

    ts = _utc_now()
    ts_slug = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    att_id = f"att-{ts_slug}-{secrets.token_hex(4)}"
    args_canonical = json.dumps(args_payload if args_payload is not None else {}, sort_keys=True, ensure_ascii=False)
    args_sha = hashlib.sha256(args_canonical.encode("utf-8")).hexdigest()
    output_sha = hashlib.sha256(output_text.encode("utf-8")).hexdigest()

    canonical_core = {
        "okf_version": "0.2",
        "type": "Attested Computation",
        "attestation_id": att_id,
        "timestamp": ts,
        "tenant": tenant,
        "executor": {
            "id": executor_id,
            "command": command,
            "args_sha256": args_sha,
            "output_sha256": output_sha,
            "exit_code": int(exit_code),
        },
        "attester": {
            "id": attester_id,
            "resource": attester_resource,
        },
        "linked_nodes": norm_nodes,
        "status": "attested" if int(exit_code) == 0 else "failed",
    }
    receipt_digest = _compute_receipt_digest(canonical_core)
    record = json.loads(json.dumps(canonical_core))
    record["executor"]["receipt"] = receipt_digest

    saved_path: Path | None = None
    if not dry_run:
        target_dir = output_dir or (root / "_attestations")
        target_dir.mkdir(parents=True, exist_ok=True)
        saved_path = target_dir / f"{att_id}.json"
        saved_path.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8", newline="\n")
        log_metric(
            root,
            "attested_computation",
            attestation_id=att_id,
            executor=executor_id,
            attester=attester_id,
            linked_node_count=len(norm_nodes),
            status=record["status"],
        )

    return record, saved_path


def verify_attestation(root: Path, receipt_path: Path) -> tuple[bool, list[str]]:
    errors: list[str] = []
    try:
        record = json.loads(receipt_path.read_text(encoding="utf-8-sig"))
    except (OSError, json.JSONDecodeError) as exc:
        return False, [f"invalid JSON in {receipt_path.name}: {exc}"]

    if not isinstance(record, dict):
        return False, ["attestation record must be a JSON object"]
    if record.get("okf_version") != "0.2":
        errors.append(f"unexpected okf_version: {record.get('okf_version')!r}")
    if record.get("type") != "Attested Computation":
        errors.append(f"unexpected type: {record.get('type')!r} (expected 'Attested Computation')")

    executor = record.get("executor")
    attester = record.get("attester")
    linked = record.get("linked_nodes")
    if not isinstance(executor, dict) or not isinstance(attester, dict) or not isinstance(linked, list):
        return False, errors + ["missing executor, attester, or linked_nodes"]

    claimed_receipt = executor.get("receipt")
    if not isinstance(claimed_receipt, str) or not claimed_receipt.startswith("sha256:"):
        errors.append("missing or malformed executor.receipt")

    errors.extend(_validate_resource_and_links(root, str(attester.get("resource", "")), [str(x) for x in linked]))

    core = json.loads(json.dumps(record))
    core["executor"].pop("receipt", None)
    expected_receipt = _compute_receipt_digest(core)
    if claimed_receipt != expected_receipt:
        errors.append(f"receipt digest mismatch: expected {expected_receipt}, got {claimed_receipt}")

    return len(errors) == 0, errors


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="OKF v0.2 Runtime Attested Computation receipts for engram."
    )
    parser.add_argument("--root", type=Path, default=v.DEFAULT_ROOT)
    sub = parser.add_subparsers(dest="command", required=True)

    p_rec = sub.add_parser("record", help="Record an OKF v0.2 Attested Computation receipt")
    p_rec.add_argument("--executor-id", default="process:engram-runtime")
    p_rec.add_argument("--exec-cmd", required=True, help="Computation name or command summary")
    p_rec.add_argument("--attester-id", default="process:engram-attest")
    p_rec.add_argument("--attester-resource", required=True, help="Resource URI/path supporting the run")
    p_rec.add_argument("--nodes", required=True, help="Comma-separated linked canonical /wiki/... paths")
    p_rec.add_argument("--output", default="", help="Captured output text to hash into output_sha256")
    p_rec.add_argument("--output-file", type=Path, help="Optional file whose contents are hashed")
    p_rec.add_argument("--exit-code", type=int, default=0)
    p_rec.add_argument("--tenant", default="default")
    p_rec.add_argument("--out-dir", type=Path)
    p_rec.add_argument("--dry-run", action="store_true")
    p_rec.add_argument("--json", action="store_true")

    p_exec = sub.add_parser("exec", help="Execute a command without shell and attest its output")
    p_exec.add_argument("--executor-id", default="process:engram-runtime")
    p_exec.add_argument("--attester-id", default="process:engram-attest")
    p_exec.add_argument("--attester-resource", required=True)
    p_exec.add_argument("--nodes", required=True)
    p_exec.add_argument("--tenant", default="default")
    p_exec.add_argument("--out-dir", type=Path)
    p_exec.add_argument("--json", action="store_true")
    p_exec.add_argument("cmd", nargs=argparse.REMAINDER)

    p_ver = sub.add_parser("verify", help="Verify one or all _attestations/ receipts")
    p_ver.add_argument("--file", type=Path, help="Verify a single attestation JSON file")
    p_ver.add_argument("--dir", type=Path, help="Directory of attestation JSON files (default: _attestations/)")

    args = parser.parse_args(argv)
    root = args.root.resolve()

    if args.command == "record":
        out_text = args.output_file.read_text(encoding="utf-8-sig") if args.output_file else args.output
        nodes = [n.strip() for n in args.nodes.split(",") if n.strip()]
        record, saved = create_attestation(
            root,
            executor_id=args.executor_id,
            command=args.exec_cmd,
            attester_id=args.attester_id,
            attester_resource=args.attester_resource,
            linked_nodes=nodes,
            output_text=out_text,
            exit_code=args.exit_code,
            tenant=args.tenant,
            output_dir=args.out_dir.resolve() if args.out_dir else None,
            dry_run=args.dry_run,
        )
        if args.json:
            print(json.dumps({"record": record, "path": str(saved) if saved else None}, indent=2))
        else:
            print(
                f"attest: {record['attestation_id']} type={record['type']!r} "
                f"receipt={record['executor']['receipt']} saved={saved}"
            )
        return 0

    if args.command == "exec":
        cmd_argv = list(args.cmd)
        if cmd_argv and cmd_argv[0] == "--":
            cmd_argv = cmd_argv[1:]
        if not cmd_argv:
            parser.error("exec requires a command after '--'")
        proc = subprocess.run(cmd_argv, cwd=str(root), capture_output=True, text=True, encoding="utf-8", errors="replace")
        combined_output = proc.stdout + ("\n[stderr]\n" + proc.stderr if proc.stderr else "")
        nodes = [n.strip() for n in args.nodes.split(",") if n.strip()]
        record, saved = create_attestation(
            root,
            executor_id=args.executor_id,
            command=" ".join(cmd_argv),
            attester_id=args.attester_id,
            attester_resource=args.attester_resource,
            linked_nodes=nodes,
            output_text=combined_output,
            args_payload={"argv": cmd_argv},
            exit_code=proc.returncode,
            tenant=args.tenant,
            output_dir=args.out_dir.resolve() if args.out_dir else None,
        )
        if args.json:
            print(json.dumps({"record": record, "path": str(saved)}, indent=2))
        else:
            print(f"attest exec: {record['attestation_id']} exit={proc.returncode} receipt={record['executor']['receipt']} saved={saved}")
        return proc.returncode

    if args.command == "verify":
        if args.file:
            ok, errs = verify_attestation(root, args.file.resolve())
            print(f"verify {args.file.name}: {'PASS' if ok else 'FAIL'}")
            for e in errs:
                print(f"  - {e}")
            return 0 if ok else 1

        att_dir = (args.dir or (root / "_attestations")).resolve()
        files = sorted(att_dir.glob("*.json")) if att_dir.is_dir() else []
        bad = 0
        for fp in files:
            ok, errs = verify_attestation(root, fp)
            if not ok:
                bad += 1
                print(f"FAIL {fp.name}: {'; '.join(errs)}")
        print(f"attest verify: {len(files)} receipt(s), {bad} failure(s)")
        return 1 if bad else 0

    return 0


if __name__ == "__main__":
    raise SystemExit(main())