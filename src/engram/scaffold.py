"""Vault initialization, progressive tier upgrades, and Git worktree orchestration."""

from __future__ import annotations

import argparse
from datetime import datetime, timedelta, timezone
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
from typing import Any

from ._paths import (
    detect_vault_tier,
    read_vault_config,
    resolve_vault_root,
    templates_dir,
    write_vault_config,
)
from . import validate as v


def _now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _future_date_iso(days: int = 180) -> str:
    return (datetime.now(timezone.utc) + timedelta(days=days)).date().isoformat()


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _copy_if_missing(src: Path, dst: Path) -> bool:
    if dst.exists():
        return False
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_bytes(src.read_bytes())
    return True


def _backfill_tier4_frontmatter(doc_path: Path) -> bool:
    """Safely add default trust_tier/tenant/acl to legacy Tier 1-3 nodes without altering body."""
    text = doc_path.read_text(encoding="utf-8-sig")
    yaml_text, body = v.split_frontmatter(text)
    if yaml_text is None:
        return False
    try:
        fm = v.parse_yaml(yaml_text)
    except v.YamlError:
        return False

    additions: list[str] = []
    if "trust_tier" not in fm:
        additions.append("trust_tier: trusted")
    if "tenant" not in fm:
        additions.append("tenant: default")
    if "acl" not in fm:
        additions.extend(["acl:", "  - engram-reader", "  - engram-admin"])
    if not additions:
        return False

    yaml_lines = yaml_text.splitlines() + additions
    new_text = "---\n" + "\n".join(yaml_lines) + "\n---\n" + body.lstrip("\r\n")
    doc_path.write_text(new_text, encoding="utf-8", newline="\n")
    return True


def _ensure_moc_covers_canonical(root: Path) -> Path | None:
    mocs_dir = root / "wiki" / "mocs"
    mocs_dir.mkdir(parents=True, exist_ok=True)
    overview = mocs_dir / "overview.md"
    existing_links: set[str] = set()
    for moc in mocs_dir.glob("*.md"):
        for m in v.LINK_RE.finditer(v.strip_code(moc.read_text(encoding="utf-8-sig"))):
            existing_links.add(m.group(1).strip().split("#", 1)[0])

    canonical = [
        p
        for p in v.iter_nodes(root)
        if v.relpath(p, root).startswith("wiki/") and not v.relpath(p, root).startswith("wiki/mocs/")
    ]
    missing = [f"/{v.relpath(p, root)}" for p in canonical if f"/{v.relpath(p, root)}" not in existing_links]

    if not overview.is_file():
        now = _now_iso()
        stale = _future_date_iso()
        bullet_lines = [f"- [{p}]({p})" for p in missing] or ["- No canonical nodes yet."]
        first_src = (
            f"  - id: welcome\n    resource: /_sources/welcome.md\n    sha256: {v.sha256_file(root / '_sources' / 'welcome.md')}"
            if (root / "_sources" / "welcome.md").is_file()
            else "  []"
        )
        src_block = f"sources:\n{first_src}" if (root / "_sources" / "welcome.md").is_file() else "sources: []"
        cite = "[^welcome]" if (root / "_sources" / "welcome.md").is_file() else ""
        content = (
            "---\n"
            "type: MOC\n"
            'title: "Vault Overview"\n'
            "status: stable\n"
            "generated:\n"
            "  by: process:engram-init\n"
            f"  at: {now}\n"
            "verified:\n"
            "  - by: process:engram-init\n"
            f"    at: {now}\n"
            f"stale_after: {stale}\n"
            f"{src_block}\n"
            "---\n\n"
            "# Vault Overview\n\n"
            f"Domain entry point indexing canonical knowledge nodes.{cite}\n\n"
            "## Canonical Nodes\n\n"
            + "\n".join(bullet_lines)
            + "\n"
        )
        overview.write_text(content, encoding="utf-8", newline="\n")
        return overview
    return None


def _ensure_tier_resources(root: Path, tier: int, starter_created: list[str]) -> None:
    tdir = templates_dir()
    if tier >= 1:
        for rel in ("_sources", "research", "wiki/concepts", "wiki/entities", "wiki/decisions", "_archive"):
            (root / rel).mkdir(parents=True, exist_ok=True)
            keep = root / rel / ".gitkeep"
            if not any((root / rel).iterdir()):
                keep.write_text("", encoding="utf-8")
        _copy_if_missing(tdir / ".gitignore", root / ".gitignore")
    if tier >= 2:
        (root / "wiki" / "mocs").mkdir(parents=True, exist_ok=True)
        moc = _ensure_moc_covers_canonical(root)
        if moc:
            starter_created.append(v.relpath(moc, root))
        _copy_if_missing(tdir / ".mcp.json", root / ".mcp.json")
    if tier >= 3:
        (root / ".claims").mkdir(parents=True, exist_ok=True)
        _copy_if_missing(tdir / "docker-compose.yml", root / "docker-compose.yml")
    if tier >= 4:
        (root / "_quarantine").mkdir(parents=True, exist_ok=True)
        (root / "schema").mkdir(parents=True, exist_ok=True)
        for name in ("engram.yaml", "engram.schema.json", "engram.shacl.ttl", "allowlist.yaml"):
            _copy_if_missing(tdir / "schema" / name, root / "schema" / name)
        for node_path in v.iter_nodes(root):
            _backfill_tier4_frontmatter(node_path)
    if tier >= 5:
        (root / "_errors").mkdir(parents=True, exist_ok=True)
        (root / "_attestations").mkdir(parents=True, exist_ok=True)
        (root / "_quarantine").mkdir(parents=True, exist_ok=True)
        _copy_if_missing(tdir / "error_book.yaml", root / "_errors" / "error_book.yaml")
        _copy_if_missing(tdir / "lessons.md", root / "_quarantine" / "lessons.md")


def init_vault(root: Path, tier: int = 1, force: bool = False) -> dict[str, Any]:
    """Initialize a new engram vault at `root` configured for Tier `tier` (1..5)."""
    if tier < 1 or tier > 5:
        raise ValueError(f"tier must be between 1 and 5; got {tier}")
    if (root / ".engram.json").is_file() and not force:
        raise FileExistsError(f"Vault already initialized at {root} (pass --force or use 'engram upgrade')")

    root.mkdir(parents=True, exist_ok=True)
    tdir = templates_dir()
    now = _now_iso()
    stale = _future_date_iso()
    created: list[str] = []

    # Starter immutable source note
    sources_dir = root / "_sources"
    sources_dir.mkdir(parents=True, exist_ok=True)
    welcome_src = sources_dir / "welcome.md"
    if not welcome_src.exists():
        welcome_text = (
            "# Engram Vault Bootstrap Note\n\n"
            f"Initialized at {now} for Tier {tier} knowledge compilation.\n"
            "Git-tracked Markdown is the canonical source of truth; raw inputs in _sources/ stay immutable.\n"
        )
        welcome_src.write_text(welcome_text, encoding="utf-8", newline="\n")
        created.append("_sources/welcome.md")
    src_sha = v.sha256_file(welcome_src)

    # Starter canonical decision referencing the raw note
    dec_dir = root / "wiki" / "decisions"
    dec_dir.mkdir(parents=True, exist_ok=True)
    starter_dec = dec_dir / "0001-initial-vault.md"
    if not starter_dec.exists():
        tier4_extra = (
            "trust_tier: trusted\n"
            "tenant: default\n"
            "acl:\n"
            "  - engram-reader\n"
            "  - engram-admin\n"
            if tier >= 4
            else ""
        )
        moc_link = " Indexed in [/wiki/mocs/overview.md](/wiki/mocs/overview.md)." if tier >= 2 else ""
        dec_content = (
            "---\n"
            "type: Decision\n"
            'title: "Initialize Git-backed knowledge vault"\n'
            "status: stable\n"
            "generated:\n"
            "  by: process:engram-init\n"
            f"  at: {now}\n"
            "verified:\n"
            "  - by: process:engram-init\n"
            f"    at: {now}\n"
            f"stale_after: {stale}\n"
            f"{tier4_extra}"
            "sources:\n"
            "  - id: welcome\n"
            "    resource: /_sources/welcome.md\n"
            f"    sha256: {src_sha}\n"
            "---\n\n"
            "# 0001 — Initialize Git-backed knowledge vault\n\n"
            "## Context\n\n"
            f"All durable decisions and domain synthesis are stored as plain Markdown under Git with SHA-256 provenance.{moc_link}[^welcome]\n\n"
            "## References\n\n"
            "[^welcome]: [/_sources/welcome.md](/_sources/welcome.md)\n"
        )
        starter_dec.write_text(dec_content, encoding="utf-8", newline="\n")
        created.append("wiki/decisions/0001-initial-vault.md")

    # Optional starter .claims sidecar when initializing directly at Tier 3+
    if tier >= 3:
        claims_dir = root / ".claims" / "decisions"
        claims_dir.mkdir(parents=True, exist_ok=True)
        span_sha, herr = v.compute_span_sha256(welcome_src, 3, 4)
        if not herr and span_sha:
            sc_path = claims_dir / "0001-initial-vault.json"
            sc_payload = {
                "page": "/wiki/decisions/0001-initial-vault.md",
                "claims": [
                    {
                        "id": "claim-git-markdown-truth",
                        "statement": "Git-tracked Markdown is the canonical source of truth; raw inputs in _sources/ stay immutable.",
                        "source_id": "welcome",
                        "span": "/_sources/welcome.md#L3-L4",
                        "span_sha256": span_sha,
                        "status": "valid",
                    }
                ],
            }
            sc_path.write_text(json.dumps(sc_payload, indent=2) + "\n", encoding="utf-8", newline="\n")
            created.append(".claims/decisions/0001-initial-vault.json")

    agents_src = tdir / "agents" / f"tier{tier}.md"
    agents_bytes = agents_src.read_bytes()
    (root / "AGENTS.md").write_bytes(agents_bytes)
    created.append("AGENTS.md")

    log_path = root / "log.md"
    if not log_path.exists():
        log_path.write_text(
            "# Engram Activity Log\n\n"
            f"## {now} | ingest\n"
            f"- Initialized Tier {tier} vault with [_sources/welcome.md](/_sources/welcome.md) "
            "and [wiki/decisions/0001-initial-vault.md](/wiki/decisions/0001-initial-vault.md).\n",
            encoding="utf-8",
            newline="\n",
        )
        created.append("log.md")

    _ensure_tier_resources(root, tier, created)
    write_vault_config(
        root,
        tier,
        extra={"agents_template_sha256": _sha256_bytes(agents_bytes)},
    )
    created.append(".engram.json")
    return {"root": str(root), "tier": tier, "created": created}


def upgrade_vault(
    root: Path,
    to_tier: int,
    force_agents: bool = False,
) -> dict[str, Any]:
    """Non-destructively upgrade an existing vault to Tier `to_tier` (2..5)."""
    if to_tier < 2 or to_tier > 5:
        raise ValueError(f"--to must be between 2 and 5; got {to_tier}")
    if not root.is_dir():
        raise FileNotFoundError(f"Vault directory not found: {root}")

    cur_tier = detect_vault_tier(root)
    tdir = templates_dir()
    created: list[str] = []

    for step_tier in range(max(1, cur_tier), to_tier + 1):
        _ensure_tier_resources(root, step_tier, created)

    # Upgrade AGENTS.md only if untouched template or explicitly forced.
    cfg = read_vault_config(root)
    agents_path = root / "AGENTS.md"
    new_agents_bytes = (tdir / "agents" / f"tier{to_tier}.md").read_bytes()
    agents_action = "preserved-custom"
    if not agents_path.is_file() or force_agents:
        agents_path.write_bytes(new_agents_bytes)
        agents_action = "updated"
    else:
        cur_sha = _sha256_bytes(agents_path.read_bytes())
        known_hashes = {cfg.get("agents_template_sha256")} | {
            _sha256_bytes((tdir / "agents" / f"tier{t}.md").read_bytes()) for t in range(1, 6)
        }
        if cur_sha in known_hashes:
            agents_path.write_bytes(new_agents_bytes)
            agents_action = "updated"
        else:
            side_template = root / f"AGENTS.tier{to_tier}.recommended.md"
            side_template.write_bytes(new_agents_bytes)
            agents_action = f"preserved-custom (wrote {side_template.name})"

    write_vault_config(
        root,
        to_tier,
        extra={"agents_template_sha256": _sha256_bytes(new_agents_bytes)},
    )

    log_path = root / "log.md"
    if log_path.is_file():
        now = _now_iso()
        moc_note = (
            " Added hub [/wiki/mocs/overview.md](/wiki/mocs/overview.md)."
            if "wiki/mocs/overview.md" in created
            else ""
        )
        with log_path.open("a", encoding="utf-8", newline="\n") as handle:
            handle.write(
                f"\n## {now} | audit\n"
                f"- Upgraded vault from Tier {cur_tier} to Tier {to_tier} (AGENTS.md: {agents_action}).{moc_note}\n"
            )

    return {
        "root": str(root),
        "from_tier": cur_tier,
        "to_tier": to_tier,
        "agents_md": agents_action,
        "added_paths": created,
    }


def _find_sh_or_run(root: Path, template_rel: str, pass_args: list[str]) -> int:
    sh_bin = shutil.which("sh") or shutil.which("bash")
    script_path = templates_dir() / template_rel
    if sh_bin:
        proc = subprocess.run([sh_bin, str(script_path), *pass_args], cwd=root)
        return proc.returncode
    print(f"POSIX shell 'sh' not found on PATH; script located at {script_path}", file=sys.stderr)
    return 127


def main_init(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Initialize a new engram vault (Tier 1..5).")
    parser.add_argument("directory", type=Path, help="Target vault directory to create/initialize")
    parser.add_argument("--tier", type=int, choices=(1, 2, 3, 4, 5), default=1, help="Target tier (default: 1)")
    parser.add_argument("--force", action="store_true", help="Re-initialize existing vault config")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)

    target = args.directory.expanduser().resolve()
    try:
        res = init_vault(target, tier=args.tier, force=args.force)
    except FileExistsError as exc:
        print(f"engram init: {exc}", file=sys.stderr)
        return 1

    if args.json:
        print(json.dumps(res, indent=2))
    else:
        print(f"Initialized engram Tier {res['tier']} vault at {res['root']}")
        print(f"Next: engram validate {target}")
    return 0


def main_upgrade(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Upgrade an existing engram vault non-destructively.")
    parser.add_argument("directory", nargs="?", type=Path, default=None, help="Vault root directory")
    parser.add_argument("--root", type=Path, default=None)
    parser.add_argument("--to", type=int, choices=(2, 3, 4, 5), required=True, help="Target tier (2..5)")
    parser.add_argument("--force-agents", action="store_true", help="Overwrite customized AGENTS.md with new tier template")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)

    root = resolve_vault_root(args.root or args.directory)
    try:
        res = upgrade_vault(root, to_tier=args.to, force_agents=args.force_agents)
    except (FileNotFoundError, ValueError) as exc:
        print(f"engram upgrade: {exc}", file=sys.stderr)
        return 1

    if args.json:
        print(json.dumps(res, indent=2))
    else:
        print(f"Upgraded {res['root']} from Tier {res['from_tier']} -> Tier {res['to_tier']} (AGENTS.md: {res['agents_md']})")
    return 0


def main_consolidate(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run isolated Git worktree consolidation pass.")
    parser.add_argument("directory", nargs="?", default=None)
    parser.add_argument("--repair", action="store_true")
    args, rest = parser.parse_known_args(argv)
    root = resolve_vault_root(args.directory)
    extra = ["--root", str(root), *(["--repair"] if args.repair else []), *rest]
    return _find_sh_or_run(root, "hooks/consolidate.sh", extra)


def main_merge_queue(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Serialized multi-agent worktree merge queue.")
    parser.add_argument("--root", type=Path, default=None)
    args, rest = parser.parse_known_args(argv)
    root = resolve_vault_root(args.root)
    return _find_sh_or_run(root, "hooks/merge_queue.sh", rest)
