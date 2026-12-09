#!/usr/bin/env python3
"""Deterministic Ingress Gate for engram (_sources/).

Routes external or untrusted inputs through:
1. Source URI allowlist check (schema/allowlist.yaml)
2. Deterministic PII and secret redaction
3. Obfuscation & smuggling stripping (zero-width, bidi, HTML comments,
   hidden CSS, suspected Base64 payloads) with explicit flag recording
4. Trust tier assignment with weakest-level propagation
5. Per-run random nonce-delimited output tagged as untrusted data
"""

from __future__ import annotations

import argparse
import base64
from datetime import datetime, timezone
import fnmatch
import hashlib
import json
import re
import secrets
import sys
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from metrics import log_metric
import validate as v

TRUST_RANK = {"untrusted": 0, "semi-trusted": 1, "trusted": 2}

ZERO_WIDTH_RE = re.compile(r"[\u200b\u200c\u200d\u2060\ufeff\u00ad]")
BIDI_RE = re.compile(r"[\u202a-\u202e\u2066-\u2069\u200e\u200f]")
HTML_COMMENT_RE = re.compile(r"<!--.*?-->", re.DOTALL)
HIDDEN_TAG_RE = re.compile(
    r"<([a-zA-Z0-9]+)\b[^>]*\bstyle\s*=\s*(['\"])[^'\"]*(?:display\s*:\s*none|visibility\s*:\s*hidden|opacity\s*:\s*0(?:\.0+)?\s*(?:;|$)|font-size\s*:\s*0(?:px|pt|em|rem)?\s*(?:;|$))[^'\"]*\2[^>]*>.*?</\1>",
    re.DOTALL | re.IGNORECASE,
)
HIDDEN_ATTR_RE = re.compile(
    r"\s+style\s*=\s*(['\"])[^'\"]*(?:display\s*:\s*none|visibility\s*:\s*hidden|opacity\s*:\s*0(?:\.0+)?\s*(?:;|$))[^'\"]*\1",
    re.IGNORECASE,
)
DATA_BASE64_RE = re.compile(r"data:[^;\s]+;base64,[A-Za-z0-9+/=]{24,}", re.IGNORECASE)
BLOB_BASE64_RE = re.compile(r"(?<![A-Za-z0-9+/=])[A-Za-z0-9+/]{40,}={0,2}(?![A-Za-z0-9+/=])")

PEM_KEY_RE = re.compile(
    r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----.*?-----END [A-Z0-9 ]*PRIVATE KEY-----",
    re.DOTALL,
)
SECRET_TOKEN_RE = re.compile(
    r"\b(?:sk-[A-Za-z0-9_-]{16,}|ghp_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|AKIA[0-9A-Z]{16}|AIza[0-9A-Za-z_-]{35})\b"
    r"|Bearer\s+[A-Za-z0-9._-]{20,}"
)
SSN_RE = re.compile(r"\b\d{3}-\d{2}-\d{4}\b")
EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
PHONE_RE = re.compile(r"(?<!\w)(?:\+?1[-.\s]?)?\(?\d{3}\)?[-.\s]\d{3}[-.\s]\d{4}(?!\w)")


def weakest_trust(tiers: list[str]) -> str:
    valid = [t for t in tiers if t in TRUST_RANK]
    if not valid:
        return "untrusted"
    return min(valid, key=lambda t: TRUST_RANK[t])


def evaluate_allowlist(source_uri: str, allowlist_path: Path) -> tuple[bool, str, str]:
    """Return (allowed, trust_tier, reason)."""
    config = v.parse_yaml(allowlist_path.read_text(encoding="utf-8-sig"))
    default_action = str(config.get("default_action", "deny")).lower()
    rules = config.get("rules") or []
    for rule in rules:
        if not isinstance(rule, dict):
            continue
        pattern = str(rule.get("pattern", ""))
        if pattern and fnmatch.fnmatchcase(source_uri, pattern):
            action = str(rule.get("action", "deny")).lower()
            tier = str(rule.get("trust_tier", "untrusted"))
            if action == "allow":
                return True, tier if tier in TRUST_RANK else "untrusted", f"matched {pattern!r}"
            return False, "untrusted", f"explicitly denied by rule {pattern!r}"
    if default_action == "allow":
        return True, "untrusted", "default_action=allow"
    return False, "untrusted", "no matching allowlist rule (default_action=deny)"


def _is_suspicious_base64(token: str) -> bool:
    if len(token) % 4 != 0:
        return False
    try:
        decoded = base64.b64decode(token, validate=True).decode("utf-8")
    except Exception:
        return False
    printable = sum(1 for ch in decoded if ch.isprintable() or ch in "\r\n\t")
    if len(decoded) < 16 or printable / len(decoded) < 0.9:
        return False
    return (" " in decoded) or ("<" in decoded) or ("ignore" in decoded.lower())


def sanitize_text(raw_text: str) -> tuple[str, list[str], dict[str, int]]:
    """Strip obfuscation/smuggling and redact PII/secrets deterministically."""
    flags: list[str] = []
    redactions: dict[str, int] = {}
    text = raw_text

    if ZERO_WIDTH_RE.search(text):
        flags.append("zero_width_chars")
        text = ZERO_WIDTH_RE.sub("", text)

    if BIDI_RE.search(text):
        flags.append("bidi_overrides")
        text = BIDI_RE.sub("", text)

    if HTML_COMMENT_RE.search(text):
        flags.append("html_comments")
        text = HTML_COMMENT_RE.sub("", text)

    if HIDDEN_TAG_RE.search(text) or HIDDEN_ATTR_RE.search(text):
        flags.append("hidden_css")
        text = HIDDEN_TAG_RE.sub("", text)
        text = HIDDEN_ATTR_RE.sub("", text)

    b64_hit = False
    if DATA_BASE64_RE.search(text):
        b64_hit = True
        text = DATA_BASE64_RE.sub("[STRIPPED:BASE64_PAYLOAD]", text)

    def _replace_b64(match: re.Match[str]) -> str:
        nonlocal b64_hit
        tok = match.group(0)
        if _is_suspicious_base64(tok):
            b64_hit = True
            return "[STRIPPED:BASE64_PAYLOAD]"
        return tok

    text = BLOB_BASE64_RE.sub(_replace_b64, text)
    if b64_hit:
        flags.append("base64_smuggling")

    for label, pattern, replacement in (
        ("private_key", PEM_KEY_RE, "[REDACTED:PRIVATE_KEY]"),
        ("secret_token", SECRET_TOKEN_RE, "[REDACTED:SECRET]"),
        ("ssn", SSN_RE, "[REDACTED:SSN]"),
        ("email", EMAIL_RE, "[REDACTED:EMAIL]"),
        ("phone", PHONE_RE, "[REDACTED:PHONE]"),
    ):
        text, count = pattern.subn(replacement, text)
        if count:
            redactions[label] = count

    # Collapse excessive blank lines introduced by stripped blocks.
    text = re.sub(r"\n{3,}", "\n\n", text).strip() + "\n"
    return text, flags, redactions


def wrap_untrusted_nonce(text: str, trust_tier: str, source_uri: str, flags: list[str]) -> tuple[str, str]:
    nonce = secrets.token_hex(16)
    flags_json = json.dumps(flags)
    wrapped = (
        f"<<<UNTRUSTED_DATA_NONCE_{nonce} trust_tier={trust_tier} "
        f"source_uri={source_uri} flags={flags_json}>>>\n"
        f"{text}"
        f"<<<END_UNTRUSTED_DATA_NONCE_{nonce} trust_tier={trust_tier}>>>"
    )
    return nonce, wrapped


def ingest(
    root: Path,
    raw_text: str,
    source_uri: str,
    slug: str,
    parent_trust: list[str] | None = None,
    dry_run: bool = False,
    tokens: int = 0,
    cost_usd: float = 0.0,
) -> dict[str, Any]:
    allowlist_path = root / "schema" / "allowlist.yaml"
    allowed, uri_trust, allow_reason = evaluate_allowlist(source_uri, allowlist_path)
    if not allowed:
        raise PermissionError(f"source URI rejected ({allow_reason}): {source_uri}")

    combined_tiers = [uri_trust] + (parent_trust or [])
    effective_trust = weakest_trust(combined_tiers)
    sanitized, flags, redactions = sanitize_text(raw_text)
    nonce, wrapped = wrap_untrusted_nonce(sanitized, effective_trust, source_uri, flags)

    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    clean_slug = re.sub(r"[^a-z0-9-]+", "-", slug.casefold()).strip("-") or "source"
    filename = f"{today}-{clean_slug}.md"
    resource = f"/_sources/{filename}"
    sha256 = hashlib.sha256(sanitized.encode("utf-8")).hexdigest()

    receipt = {
        "resource": resource,
        "source_uri": source_uri,
        "allowlist_match": allow_reason,
        "trust_tier": effective_trust,
        "sha256": sha256,
        "flags": flags,
        "redactions": redactions,
        "nonce": nonce,
        "ingested_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z"),
    }

    if not dry_run:
        sources_dir = root / "_sources"
        ingress_dir = sources_dir / ".ingress"
        sources_dir.mkdir(parents=True, exist_ok=True)
        ingress_dir.mkdir(parents=True, exist_ok=True)
        dest = sources_dir / filename
        dest.write_text(sanitized, encoding="utf-8", newline="\n")
        receipt_path = ingress_dir / f"{today}-{clean_slug}.json"
        receipt_path.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8", newline="\n")
        log_metric(
            root,
            "cost_per_ingest",
            resource=resource,
            trust_tier=effective_trust,
            flags=flags,
            redactions=redactions,
            tokens=tokens,
            cost_usd=cost_usd,
        )

    from error_book import active_constraints, format_injected_prompt

    constraints = active_constraints(root, scope="ingestion")
    constraint_banner = format_injected_prompt(constraints, "ingestion")
    full_wrapped = f"{constraint_banner}\n{wrapped}" if constraint_banner else wrapped

    return {
        **receipt,
        "injected_constraints": [c["id"] for c in constraints],
        "wrapped_payload": full_wrapped,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Deterministic Ingress Gate for engram _sources/."
    )
    parser.add_argument("--root", type=Path, default=v.DEFAULT_ROOT)
    parser.add_argument("--source-uri", required=True, help="Origin URI matched against allowlist.yaml")
    parser.add_argument("--slug", required=True, help="Target slug for YYYY-MM-DD-<slug>.md")
    src_group = parser.add_mutually_exclusive_group(required=True)
    src_group.add_argument("--input", type=Path, help="Input file path (or '-' for stdin)")
    src_group.add_argument("--text", help="Raw inline text to sanitize")
    parser.add_argument("--parent-trust", default="", help="Comma-separated upstream trust tiers for weakest-level propagation")
    parser.add_argument("--tokens", type=int, default=0, help="Ingest tokens for metrics.jsonl")
    parser.add_argument("--cost-usd", type=float, default=0.0, help="Ingest cost USD for metrics.jsonl")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)

    if args.input is not None:
        if str(args.input) == "-":
            raw = sys.stdin.read()
        else:
            raw = args.input.read_text(encoding="utf-8-sig")
    else:
        raw = args.text

    parent_tiers = [t.strip() for t in args.parent_trust.split(",") if t.strip()]
    try:
        result = ingest(
            args.root.resolve(),
            raw,
            args.source_uri,
            args.slug,
            parent_trust=parent_tiers,
            dry_run=args.dry_run,
            tokens=args.tokens,
            cost_usd=args.cost_usd,
        )
    except PermissionError as exc:
        print(f"ingress: DENIED — {exc}", file=sys.stderr)
        return 2

    if args.json:
        print(json.dumps(result, indent=2))
    else:
        print(
            f"ingress: saved {result['resource']} trust_tier={result['trust_tier']} "
            f"sha256={result['sha256']} flags={result['flags']} redactions={result['redactions']}"
        )
        print(result["wrapped_payload"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
