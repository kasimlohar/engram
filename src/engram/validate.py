"""Deterministic validator for the engram Markdown knowledge graph.

Checks:
1. Every research/ and wiki/ page has parseable OKF v0.2 frontmatter with
   the required fields and valid value shapes (plus compiled LinkML JSON Schema).
2. Every bundle-relative Markdown link resolves to a file inside the vault.
3. Every typed-edge target (depends_on, supersedes, contradicts, related,
   same_as, different_from) resolves to a file inside the vault.
4. Every sources[].sha256 matches the current hash of its /_sources/ file.
5. Every page past stale_after is reported as STALE and fails the run.
6. Every wiki/ page with zero incoming bundle links or typed edges is
   reported as an orphan.
7. Candidate duplicate wiki/ pages are reported when normalized filenames,
   titles, or aliases collide.
8. Open `> CONFLICT:` callouts without a `Resolution:` line are reported.
9. Source-span hashes in `.claims/` sidecars match referenced lines in `_sources/`.
10. `AGENTS.md` stays strictly under 150 instructions with inline why-comments.
"""

from __future__ import annotations

import argparse
from datetime import date, datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import sys
from typing import Any
from urllib.parse import unquote

from .metrics import count_quarantined, log_metric

DEFAULT_ROOT = Path(".")
NODE_DIRS = ("research", "wiki")
LINK_DIRS = ("research", "wiki")
LINK_ROOT_DOCS = ("AGENTS.md", "log.md")
STATUSES = {"draft", "stable", "deprecated", "archived"}
REQUIRED_FIELDS = (
    "type",
    "title",
    "status",
    "generated",
    "stale_after",
    "sources",
    "trust_tier",
    "tenant",
    "acl",
)
TRUST_TIERS = {"trusted", "semi-trusted", "untrusted"}
EDGE_FIELDS = (
    "depends_on",
    "supersedes",
    "contradicts",
    "related",
    "same_as",
    "different_from",
)
CLAIMS_DIR = ".claims"
SPAN_RE = re.compile(r"^(/[^\s#]+)#L(\d+)(?:-L(\d+))?$")
REQUIRED_PATHS = (
    "_sources",
    "_quarantine",
    "_quarantine/lessons.md",
    "_errors",
    "_errors/error_book.yaml",
    "_attestations",
    ".claims",
    "schema",
    "schema/engram.yaml",
    "schema/engram.schema.json",
    "schema/allowlist.yaml",
    "research",
    "wiki",
    "wiki/concepts",
    "wiki/entities",
    "wiki/decisions",
    "wiki/mocs",
    "_archive",
    "AGENTS.md",
    "log.md",
)

KEY_RE = re.compile(r"^([A-Za-z_][A-Za-z0-9_.-]*):(?:[ \t]+(.*))?$")
FOOTNOTE_REF_RE = re.compile(r"\[\^([^\]\s]+)\](?!:)")
LINK_RE = re.compile(
    r"!?\[[^\]\n]*\]\(\s*(<[^>\n]*>|[^)\s]+)(?:\s+[\"'][^)\n]*[\"'])?\s*\)"
)
FENCED_CODE_RE = re.compile(r"(?ms)^[ \t]*(`{3,}|~{3,}).*?^[ \t]*\1[ \t]*$")
INLINE_CODE_RE = re.compile(r"`[^`\n]*`")
SHA256_RE = re.compile(r"^[0-9a-fA-F]{64}$")
SCHEME_RE = re.compile(r"^[A-Za-z][A-Za-z0-9+.-]*:")
NORMALIZE_RE = re.compile(r"[^a-z0-9]+")
CONFLICT_RE = re.compile(
    r"^\s*>\s*(?:\*\*)?CONFLICT:(?:\*\*)?\s*(.*)$", re.IGNORECASE
)
RESOLUTION_RE = re.compile(
    r"^\s*>\s*(?:\*\*)?(?:RESOLUTION|RESOLVED)(?:\*\*)?\s*:", re.IGNORECASE
)


class YamlError(ValueError):
    """Raised when the supported YAML subset cannot be parsed."""


class Report:
    def __init__(self) -> None:
        self.errors: list[tuple[str, str]] = []
        self.warnings: list[tuple[str, str]] = []

    def error(self, path: str, message: str) -> None:
        self.errors.append((path, message))

    def warning(self, path: str, message: str) -> None:
        self.warnings.append((path, message))


def relpath(path: Path, root: Path) -> str:
    try:
        return path.resolve().relative_to(root.resolve()).as_posix()
    except (OSError, ValueError):
        return str(path)


def split_frontmatter(text: str) -> tuple[str | None, str]:
    if text.startswith("\ufeff"):
        text = text[1:]
    match = re.match(r"\A---[ \t]*\r?\n(.*?)\r?\n---[ \t]*(?:\r?\n|\Z)", text, re.DOTALL)
    if not match:
        return None, text
    return match.group(1), text[match.end() :]


def _tokenize(yaml_text: str) -> list[tuple[int, str, int]]:
    tokens: list[tuple[int, str, int]] = []
    for lineno, raw in enumerate(yaml_text.splitlines(), start=2):
        if not raw.strip():
            continue
        stripped = raw.lstrip(" \t")
        if stripped.startswith("#"):
            continue
        prefix = raw[: len(raw) - len(stripped)]
        if "\t" in prefix:
            raise YamlError(f"tab indentation at line {lineno}; use spaces")
        indent = len(prefix)
        tokens.append((indent, stripped.rstrip(), lineno))
    return tokens


def _split_flow(text: str) -> list[str]:
    parts: list[str] = []
    buf: list[str] = []
    depth = 0
    quote: str | None = None
    for char in text:
        if quote is not None:
            buf.append(char)
            if char == quote:
                quote = None
            continue
        if char in "\"'":
            quote = char
            buf.append(char)
        elif char in "[{":
            depth += 1
            buf.append(char)
        elif char in "]}":
            depth -= 1
            buf.append(char)
        elif char == "," and depth == 0:
            parts.append("".join(buf).strip())
            buf = []
        else:
            buf.append(char)
    if buf or text.strip():
        parts.append("".join(buf).strip())
    return [part for part in parts if part]


def _scalar(text: str):
    text = text.strip()
    if not text:
        return None
    if text.startswith("[") and text.endswith("]"):
        inner = text[1:-1].strip()
        return [] if not inner else [_scalar(part) for part in _split_flow(inner)]
    if text.startswith("{") and text.endswith("}"):
        inner = text[1:-1].strip()
        if not inner:
            return {}
        result: dict[str, object] = {}
        for part in _split_flow(inner):
            key, sep, value = part.partition(":")
            if not sep:
                raise YamlError(f"invalid inline mapping entry: {part!r}")
            clean_key = key.strip().strip("\"'")
            result[clean_key] = _scalar(value.strip())
        return result
    if len(text) >= 2 and text[0] == text[-1] and text[0] in "\"'":
        if text[0] == '"':
            try:
                return json.loads(text)
            except json.JSONDecodeError:
                return text[1:-1]
        return text[1:-1].replace("''", "'")
    lowered = text.lower()
    if lowered in ("null", "~"):
        return None
    if lowered in ("true", "false"):
        return lowered == "true"
    if re.fullmatch(r"-?\d+", text):
        return int(text)
    if re.fullmatch(r"-?\d+\.\d+", text):
        return float(text)
    return text


def _key_value(text: str) -> tuple[str, str] | None:
    match = KEY_RE.match(text)
    if not match:
        return None
    return match.group(1), match.group(2) or ""


def _parse_node(tokens: list[tuple[int, str, int]], index: int, indent: int):
    if index >= len(tokens):
        return None, index
    token_indent, text, lineno = tokens[index]
    if token_indent != indent:
        raise YamlError(f"unexpected indentation at line {lineno}")
    if text == "-" or text.startswith("- "):
        return _parse_sequence(tokens, index, indent)
    return _parse_mapping(tokens, index, indent)


def _parse_mapping(tokens: list[tuple[int, str, int]], index: int, indent: int):
    result: dict[str, object] = {}
    while index < len(tokens):
        token_indent, text, lineno = tokens[index]
        if token_indent < indent:
            break
        if token_indent > indent:
            raise YamlError(f"unexpected indentation at line {lineno}")
        if text == "-" or text.startswith("- "):
            break
        pair = _key_value(text)
        if pair is None:
            raise YamlError(f"expected 'key: value' at line {lineno}")
        key, rest = pair
        if key in result:
            raise YamlError(f"duplicate key {key!r} at line {lineno}")
        index += 1
        rest = rest.strip()
        if rest:
            result[key] = _scalar(rest)
            continue
        if index >= len(tokens):
            result[key] = None
            continue
        next_indent, next_text, _ = tokens[index]
        if next_indent > indent:
            result[key], index = _parse_node(tokens, index, next_indent)
        elif next_indent == indent and (next_text == "-" or next_text.startswith("- ")):
            result[key], index = _parse_sequence(tokens, index, indent)
        else:
            result[key] = None
    return result, index


def _parse_sequence(tokens: list[tuple[int, str, int]], index: int, indent: int):
    result: list[object] = []
    while index < len(tokens):
        token_indent, text, lineno = tokens[index]
        if token_indent < indent:
            break
        if token_indent > indent:
            raise YamlError(f"unexpected indentation at line {lineno}")
        if not (text == "-" or text.startswith("- ")):
            break
        content = text[1:].strip()
        index += 1
        if not content:
            if index < len(tokens) and tokens[index][0] > indent:
                item, index = _parse_node(tokens, index, tokens[index][0])
            else:
                item = None
            result.append(item)
            continue

        pair = _key_value(content)
        if pair is None:
            result.append(_scalar(content))
            continue

        key, rest = pair
        item: dict[str, object] = {}
        if rest.strip():
            item[key] = _scalar(rest.strip())
        elif index < len(tokens) and tokens[index][0] > indent:
            item[key], index = _parse_node(tokens, index, tokens[index][0])
        else:
            item[key] = None

        if index < len(tokens) and tokens[index][0] > indent:
            continuation, index = _parse_mapping(tokens, index, tokens[index][0])
            for extra_key, extra_value in continuation.items():
                if extra_key in item:
                    raise YamlError(f"duplicate key {extra_key!r} in list item")
                item[extra_key] = extra_value
        result.append(item)
    return result, index


def parse_yaml(yaml_text: str) -> dict[str, object]:
    tokens = _tokenize(yaml_text)
    if not tokens:
        raise YamlError("frontmatter is empty")
    if tokens[0][0] != 0:
        raise YamlError("frontmatter must start at column 0")
    value, index = _parse_node(tokens, 0, 0)
    if index != len(tokens):
        raise YamlError(f"unexpected content at line {tokens[index][2]}")
    if not isinstance(value, dict):
        raise YamlError("frontmatter must be a mapping")
    return value


def parse_time(value: object) -> datetime | None:
    if not isinstance(value, str):
        return None
    text = value.strip()
    if not text:
        return None
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", text):
        try:
            parsed_date = date.fromisoformat(text)
        except ValueError:
            return None
        return datetime(
            parsed_date.year, parsed_date.month, parsed_date.day, tzinfo=timezone.utc
        )
    if text.endswith(("Z", "z")):
        text = text[:-1] + "+00:00"
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def resolve_bundle_path(root: Path, url_path: str) -> tuple[Path | None, str | None]:
    cleaned = url_path.split("#", 1)[0].split("?", 1)[0]
    cleaned = unquote(cleaned)
    if not cleaned.startswith("/"):
        return None, "is not bundle-relative (expected a leading '/')"
    resolved_root = root.resolve()
    candidate = (resolved_root / cleaned.lstrip("/")).resolve()
    try:
        candidate.relative_to(resolved_root)
    except ValueError:
        return None, "escapes the engram bundle root"
    return candidate, None


def strip_code(text: str) -> str:
    text = FENCED_CODE_RE.sub("", text)
    return INLINE_CODE_RE.sub("", text)


def parse_edge_entry(
    entry: object,
) -> tuple[str | None, str | None, str | None, str | None]:
    """Parse a typed-edge entry (string path or {target, valid_from, valid_to})."""
    if isinstance(entry, str):
        cleaned = entry.strip()
        if not cleaned:
            return None, None, None, "must be a non-empty bundle-relative path"
        return cleaned, None, None, None
    if isinstance(entry, dict):
        target = entry.get("target")
        if not isinstance(target, str) or not target.strip():
            return None, None, None, "target must be a non-empty bundle-relative path"
        valid_from = entry.get("valid_from")
        valid_to = entry.get("valid_to")
        from_dt = None
        to_dt = None
        if valid_from is not None:
            from_dt = parse_time(valid_from)
            if from_dt is None:
                return None, None, None, "valid_from must be a valid ISO-8601 timestamp"
        if valid_to is not None:
            to_dt = parse_time(valid_to)
            if to_dt is None:
                return None, None, None, "valid_to must be a valid ISO-8601 timestamp"
        if from_dt is not None and to_dt is not None and from_dt > to_dt:
            return None, None, None, "valid_from must be <= valid_to"
        return (
            target.strip(),
            str(valid_from).strip() if valid_from is not None else None,
            str(valid_to).strip() if valid_to is not None else None,
            None,
        )
    return None, None, None, "must be a bundle-relative path or {target, valid_from, valid_to} mapping"


def iter_frontmatter_edges(
    frontmatter: dict[str, object],
) -> list[tuple[str, str, str | None, str | None]]:
    """Return all typed edges as (edge_field, target, valid_from, valid_to)."""
    edges: list[tuple[str, str, str | None, str | None]] = []
    for field in EDGE_FIELDS:
        raw_list = frontmatter.get(field)
        if raw_list is None and field in ("same_as", "different_from"):
            raw_list = frontmatter.get(field.upper())
        if not isinstance(raw_list, list):
            continue
        for entry in raw_list:
            target, valid_from, valid_to, err = parse_edge_entry(entry)
            if err is None and target is not None:
                edges.append((field, target, valid_from, valid_to))
    return edges


def validate_edges(
    frontmatter: dict[str, object], root: Path, report: Report, rel: str
) -> int:
    count = 0
    for field in EDGE_FIELDS:
        targets = frontmatter.get(field)
        if targets is None and field in ("same_as", "different_from"):
            targets = frontmatter.get(field.upper())
        if targets is None:
            continue
        if not isinstance(targets, list):
            report.error(rel, f"{field} must be a list of bundle-relative paths")
            continue
        seen: set[tuple[str, str | None, str | None]] = set()
        for number, entry in enumerate(targets, start=1):
            prefix = f"{field}[{number}]"
            target, valid_from, valid_to, parse_err = parse_edge_entry(entry)
            if parse_err is not None or target is None:
                report.error(rel, f"{prefix} {parse_err}")
                continue
            count += 1
            dedupe_key = (target, valid_from, valid_to)
            if dedupe_key in seen:
                report.warning(rel, f"{prefix} duplicates {target!r}")
                continue
            seen.add(dedupe_key)
            if not target.startswith("/"):
                report.error(rel, f"{prefix} is not bundle-relative: {target!r}")
                continue
            resolved, path_error = resolve_bundle_path(root, target)
            if path_error is not None:
                report.error(rel, f"{prefix} {path_error}: {target!r}")
            elif resolved is None or not resolved.exists():
                report.error(rel, f"{prefix} target does not exist: {target!r}")
            elif not resolved.is_file():
                report.error(rel, f"{prefix} target is not a file: {target!r}")
            elif resolved.suffix.lower() != ".md":
                report.warning(
                    rel, f"{prefix} target is not Markdown: {target!r}"
                )
    return count


def _json_type_matches(value: object, expected: str) -> bool:
    if expected == "null":
        return value is None
    if expected == "boolean":
        return isinstance(value, bool)
    if expected == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    if expected == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    if expected == "string":
        return isinstance(value, str)
    if expected == "array":
        return isinstance(value, list)
    if expected == "object":
        return isinstance(value, dict)
    return True


def validate_json_schema(
    instance: object,
    schema: dict[str, object],
    defs: dict[str, object],
    loc: str = "frontmatter",
) -> list[str]:
    """Deterministic subset JSON Schema validator (zero third-party deps)."""
    if "$ref" in schema:
        ref = str(schema["$ref"])
        if ref.startswith("#/$defs/"):
            target = defs.get(ref[len("#/$defs/") :])
            if isinstance(target, dict):
                return validate_json_schema(instance, target, defs, loc)

    if "oneOf" in schema and isinstance(schema["oneOf"], list):
        branch_errors: list[list[str]] = []
        matched = 0
        for sub in schema["oneOf"]:
            if isinstance(sub, dict):
                errs = validate_json_schema(instance, sub, defs, loc)
                if not errs:
                    matched += 1
                else:
                    branch_errors.append(errs)
        if matched == 1:
            return []
        if matched > 1:
            return [f"{loc}: matched multiple oneOf branches"]
        return [branch_errors[0][0] if branch_errors else f"{loc}: failed oneOf"]

    errors: list[str] = []
    expected_type = schema.get("type")
    if isinstance(expected_type, str):
        if not _json_type_matches(instance, expected_type):
            return [f"{loc}: expected {expected_type}, got {type(instance).__name__}"]
    elif isinstance(expected_type, list):
        if not any(_json_type_matches(instance, t) for t in expected_type):
            return [f"{loc}: expected one of {expected_type}, got {type(instance).__name__}"]

    if "enum" in schema and isinstance(schema["enum"], list):
        if instance not in schema["enum"]:
            errors.append(f"{loc}: value {instance!r} not in allowed enum {schema['enum']}")

    if isinstance(instance, str):
        min_len = schema.get("minLength")
        if isinstance(min_len, int) and len(instance) < min_len:
            errors.append(f"{loc}: string length < {min_len}")
        pattern = schema.get("pattern")
        if isinstance(pattern, str) and re.fullmatch(pattern, instance) is None and re.search(pattern, instance) is None:
            errors.append(f"{loc}: value {instance!r} does not match pattern {pattern}")

    if isinstance(instance, list):
        min_items = schema.get("minItems")
        if isinstance(min_items, int) and len(instance) < min_items:
            errors.append(f"{loc}: array must contain at least {min_items} item(s)")
        item_schema = schema.get("items")
        if isinstance(item_schema, dict):
            for idx, item in enumerate(instance, start=1):
                errors.extend(validate_json_schema(item, item_schema, defs, f"{loc}[{idx}]"))

    if isinstance(instance, dict):
        required = schema.get("required")
        if isinstance(required, list):
            for req in required:
                if req not in instance:
                    errors.append(f"{loc}: missing required schema field {req!r}")
        props = schema.get("properties") if isinstance(schema.get("properties"), dict) else {}
        addl = schema.get("additionalProperties", True)
        for key, val in instance.items():
            if key in props and isinstance(props[key], dict):
                errors.extend(validate_json_schema(val, props[key], defs, f"{loc}.{key}"))
            elif addl is False:
                errors.append(f"{loc}: unknown schema property {key!r}")

    return errors


def load_compiled_schema(root: Path) -> dict[str, object] | None:
    schema_path = root / "schema" / "engram.schema.json"
    if not schema_path.is_file():
        return None
    try:
        loaded = json.loads(schema_path.read_text(encoding="utf-8-sig"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        return None
    return loaded if isinstance(loaded, dict) else None


def validate_node(
    path: Path,
    root: Path,
    report: Report,
    now: datetime,
    compiled_schema: dict[str, object] | None = None,
) -> tuple[int, int]:
    rel = relpath(path, root)
    try:
        text = path.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError) as exc:
        report.error(rel, f"cannot read as UTF-8: {exc}")
        return 0, 0

    yaml_text, body = split_frontmatter(text)
    if yaml_text is None:
        report.error(rel, "missing YAML frontmatter delimited by '---'")
        return 0, 0
    try:
        frontmatter = parse_yaml(yaml_text)
    except YamlError as exc:
        report.error(rel, f"frontmatter parse error: {exc}")
        return 0, 0

    missing = [field for field in REQUIRED_FIELDS if field not in frontmatter]
    if missing:
        report.error(rel, "missing required field(s): " + ", ".join(missing))

    if compiled_schema is not None:
        defs = compiled_schema.get("$defs")
        schema_errs = validate_json_schema(
            frontmatter,
            compiled_schema,
            defs if isinstance(defs, dict) else {},
        )
        for err in schema_errs:
            report.error(rel, f"SCHEMA: {err}")

    if rel.startswith("wiki/") and frontmatter.get("status") == "stable":
        v_list = frontmatter.get("verified")
        if not isinstance(v_list, list) or not v_list:
            report.error(rel, "canonical stable wiki/ page must include verified attestation")

    for field in ("type", "title"):
        value = frontmatter.get(field)
        if field in frontmatter and (
            not isinstance(value, str) or not value.strip()
        ):
            report.error(rel, f"{field} must be a non-empty string")

    status = frontmatter.get("status")
    if "status" in frontmatter and status not in STATUSES:
        report.error(rel, f"status must be one of {sorted(STATUSES)}; got {status!r}")

    generated = frontmatter.get("generated")
    if "generated" in frontmatter:
        if not isinstance(generated, dict):
            report.error(rel, "generated must be a mapping with by and at")
        else:
            by = generated.get("by")
            at = generated.get("at")
            if not isinstance(by, str) or not by.strip():
                report.error(rel, "generated.by must be a non-empty string")
            if parse_time(at) is None:
                report.error(rel, "generated.at must be a valid ISO-8601 timestamp")

    verified = frontmatter.get("verified")
    if verified is not None:
        if not isinstance(verified, list):
            report.error(rel, "verified must be a list when present")
        else:
            for number, entry in enumerate(verified, start=1):
                prefix = f"verified[{number}]"
                if not isinstance(entry, dict):
                    report.error(rel, f"{prefix} must be a mapping with by and at")
                    continue
                by = entry.get("by")
                at = entry.get("at")
                if not isinstance(by, str) or re.fullmatch(
                    r"(?:human|process):\S+", by
                ) is None:
                    report.error(
                        rel, f"{prefix}.by must be human:<id> or process:<id>"
                    )
                if parse_time(at) is None:
                    report.error(rel, f"{prefix}.at must be a valid ISO-8601 timestamp")

    valid_from = frontmatter.get("valid_from")
    valid_to = frontmatter.get("valid_to")
    from_dt = None
    to_dt = None
    if valid_from is not None:
        from_dt = parse_time(valid_from)
        if from_dt is None:
            report.error(rel, "valid_from must be a valid ISO-8601 date or timestamp")
    if valid_to is not None:
        to_dt = parse_time(valid_to)
        if to_dt is None:
            report.error(rel, "valid_to must be a valid ISO-8601 date or timestamp")
    if from_dt is not None and to_dt is not None and from_dt > to_dt:
        report.error(rel, "valid_from must be <= valid_to")

    stale_after = frontmatter.get("stale_after")
    if "stale_after" in frontmatter:
        stale_at = parse_time(stale_after)
        if stale_at is None:
            report.error(rel, "stale_after must be a valid ISO-8601 date or timestamp")
        elif stale_at < now:
            report.error(
                rel,
                f"STALE: stale_after {stale_after} has passed; re-verify this page",
            )

    sources = frontmatter.get("sources")
    source_ids: set[str] = set()
    source_count = 0
    if "sources" in frontmatter:
        if not isinstance(sources, list):
            report.error(rel, "sources must be a list")
        elif not sources:
            report.warning(rel, "sources is empty; cannot trace claims to evidence")
        else:
            for number, source in enumerate(sources, start=1):
                prefix = f"sources[{number}]"
                if not isinstance(source, dict):
                    report.error(rel, f"{prefix} must be a mapping")
                    continue
                source_count += 1
                source_id = source.get("id")
                resource = source.get("resource")
                expected_hash = source.get("sha256")

                if not isinstance(source_id, str) or not source_id.strip():
                    report.error(rel, f"{prefix}.id must be a non-empty string")
                elif source_id in source_ids:
                    report.error(rel, f"duplicate sources[].id: {source_id!r}")
                else:
                    source_ids.add(source_id)

                if not isinstance(resource, str) or not resource.startswith("/_sources/"):
                    report.error(
                        rel, f"{prefix}.resource must start with /_sources/"
                    )
                    continue

                target, path_error = resolve_bundle_path(root, resource)
                if path_error is not None:
                    report.error(rel, f"{prefix}.resource {path_error}")
                    continue
                if target is None or not target.is_file():
                    report.error(rel, f"{prefix}.resource file not found: {resource}")
                    continue

                actual_hash = sha256_file(target)
                if not isinstance(expected_hash, str) or SHA256_RE.fullmatch(
                    expected_hash
                ) is None:
                    report.error(
                        rel,
                        f"{prefix}.sha256 must be a 64-character hex SHA-256 digest",
                    )
                elif expected_hash.lower() != actual_hash:
                    report.error(
                        rel,
                        f"SOURCE DRIFT: {resource} expected {expected_hash.lower()}, "
                        f"found {actual_hash}",
                    )

    if source_ids:
        cleaned_body = strip_code(body)
        refs = set(FOOTNOTE_REF_RE.findall(cleaned_body))
        undefined = sorted(refs - source_ids)
        if undefined:
            report.error(
                rel,
                "footnote(s) without a matching sources[].id: " + ", ".join(undefined),
            )
        unused = sorted(source_ids - refs)
        if unused:
            report.warning(
                rel, "source(s) never cited with a footnote: " + ", ".join(unused)
            )

    edge_count = validate_edges(frontmatter, root, report, rel)
    return source_count, edge_count


def validate_links(path: Path, root: Path, report: Report) -> int:
    rel = relpath(path, root)
    try:
        text = path.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError) as exc:
        report.error(rel, f"cannot read as UTF-8: {exc}")
        return 0

    count = 0
    for match in LINK_RE.finditer(strip_code(text)):
        destination = match.group(1).strip()
        if destination.startswith("<") and destination.endswith(">"):
            destination = destination[1:-1].strip()
        if not destination:
            continue
        if destination.startswith("#") or destination.startswith("//"):
            continue
        if SCHEME_RE.match(destination):
            continue
        count += 1
        if not destination.startswith("/"):
            report.warning(
                rel,
                f"non-bundle-relative link {destination!r}; use a '/...' path",
            )
            continue
        target, path_error = resolve_bundle_path(root, destination)
        if path_error is not None:
            report.error(rel, f"link {destination!r} {path_error}")
        elif target is None or not target.exists():
            report.error(rel, f"link {destination!r} does not resolve")
        elif not target.is_file():
            report.error(rel, f"link {destination!r} resolves to a directory")
    return count


def read_frontmatter(path: Path) -> dict[str, object] | None:
    try:
        text = path.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError):
        return None
    yaml_text, _ = split_frontmatter(text)
    if yaml_text is None:
        return None
    try:
        parsed = parse_yaml(yaml_text)
    except YamlError:
        return None
    return parsed


def wiki_page_set(root: Path, nodes: list[Path]) -> set[Path]:
    wiki_root = (root / "wiki").resolve()
    pages: set[Path] = set()
    for path in nodes:
        resolved = path.resolve()
        try:
            resolved.relative_to(wiki_root)
        except ValueError:
            continue
        pages.add(resolved)
    return pages


def collect_incoming(
    root: Path, nodes: list[Path], link_docs: list[Path]
) -> dict[Path, int]:
    incoming = {page: 0 for page in wiki_page_set(root, nodes)}

    for doc in link_docs:
        try:
            text = doc.read_text(encoding="utf-8-sig")
        except (OSError, UnicodeDecodeError):
            continue
        source = doc.resolve()
        for match in LINK_RE.finditer(strip_code(text)):
            destination = match.group(1).strip()
            if destination.startswith("<") and destination.endswith(">"):
                destination = destination[1:-1].strip()
            if (
                not destination
                or destination.startswith("#")
                or destination.startswith("//")
                or SCHEME_RE.match(destination)
                or not destination.startswith("/")
            ):
                continue
            target, path_error = resolve_bundle_path(root, destination)
            if path_error is not None or target is None or not target.is_file():
                continue
            resolved = target.resolve()
            if resolved in incoming and resolved != source:
                incoming[resolved] += 1

    for node in nodes:
        frontmatter = read_frontmatter(node)
        if frontmatter is None:
            continue
        source = node.resolve()
        for _, target, _, _ in iter_frontmatter_edges(frontmatter):
            if not target.startswith("/"):
                continue
            resolved, path_error = resolve_bundle_path(root, target)
            if (
                path_error is None
                and resolved is not None
                and resolved.is_file()
                and resolved.resolve() in incoming
                and resolved.resolve() != source
            ):
                incoming[resolved.resolve()] += 1

    return incoming


def identity_keys(path: Path, frontmatter: dict[str, object]) -> dict[str, set[str]]:
    keys: dict[str, set[str]] = {}

    def add(value: object, reason: str) -> None:
        if not isinstance(value, str):
            return
        key = NORMALIZE_RE.sub("", value.casefold())
        if len(key) >= 4:
            keys.setdefault(key, set()).add(reason)

    add(path.stem, "filename")
    add(frontmatter.get("title"), "title")
    aliases = frontmatter.get("aliases")
    if isinstance(aliases, str):
        add(aliases, "alias")
    elif isinstance(aliases, list):
        for alias in aliases:
            add(alias, "alias")
    return keys


def validate_conflicts(path: Path, root: Path, report: Report) -> int:
    rel = relpath(path, root)
    try:
        text = path.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError):
        return 0
    yaml_text, body = split_frontmatter(text)
    if yaml_text is None:
        return 0

    line_offset = text[: len(text) - len(body)].count("\n")
    lines = body.splitlines()
    count = 0
    in_fence = False
    index = 0
    while index < len(lines):
        stripped = lines[index].lstrip()
        if stripped.startswith(("```", "~~~")):
            in_fence = not in_fence
            index += 1
            continue
        if in_fence:
            index += 1
            continue

        match = CONFLICT_RE.match(lines[index])
        if match is None:
            index += 1
            continue

        block = [lines[index]]
        end = index + 1
        while end < len(lines) and lines[end].lstrip().startswith(">"):
            block.append(lines[end])
            end += 1

        if not any(RESOLUTION_RE.match(line) for line in block):
            detail = match.group(1).strip() or "(no description)"
            if len(detail) > 100:
                detail = detail[:97] + "..."
            report.warning(
                rel,
                f"open CONFLICT at line {line_offset + index + 1}: {detail}",
            )
            count += 1
        index = end
    return count


def validate_hygiene(
    root: Path, nodes: list[Path], link_docs: list[Path], report: Report
) -> tuple[int, int, int]:
    incoming = collect_incoming(root, nodes, link_docs)

    orphan_count = 0
    for page in sorted(incoming, key=lambda path: relpath(path, root)):
        if incoming[page] == 0:
            orphan_count += 1
            report.warning(
                relpath(page, root),
                "orphan page: no incoming bundle link or typed edge",
            )

    groups: dict[str, dict[str, set[str]]] = {}
    for page in sorted(incoming, key=lambda path: relpath(path, root)):
        frontmatter = read_frontmatter(page)
        if frontmatter is None:
            continue
        rel = relpath(page, root)
        for key, reasons in identity_keys(page, frontmatter).items():
            groups.setdefault(key, {})[rel] = reasons

    duplicate_groups = 0
    for key in sorted(groups):
        pages = groups[key]
        if len(pages) < 2:
            continue
        duplicate_groups += 1
        details = "; ".join(
            f"{rel} ({', '.join(sorted(reasons))})"
            for rel, reasons in sorted(pages.items())
        )
        report.warning(
            "(hygiene)", f"duplicate candidate {key!r}: {details}"
        )

    conflict_count = 0
    for page in sorted(incoming, key=lambda path: relpath(path, root)):
        conflict_count += validate_conflicts(page, root, report)

    return orphan_count, duplicate_groups, conflict_count


def parse_span(span: object) -> tuple[str | None, int | None, int | None, str | None]:
    if not isinstance(span, str) or not span.strip():
        return None, None, None, "span must be a non-empty string"
    match = SPAN_RE.fullmatch(span.strip())
    if not match:
        return None, None, None, f"span must match /_sources/...#L<start>[-L<end>]: {span!r}"
    resource = match.group(1)
    start = int(match.group(2))
    end = int(match.group(3) or start)
    if start < 1 or end < start:
        return None, None, None, f"invalid line range L{start}-L{end}"
    return resource, start, end, None


def compute_span_sha256(source_path: Path, start: int, end: int) -> tuple[str | None, str | None]:
    try:
        raw = source_path.read_bytes()
    except OSError as exc:
        return None, f"cannot read source file: {exc}"
    lines = raw.splitlines()
    if end > len(lines):
        return None, f"line range L{start}-L{end} exceeds {len(lines)} line(s)"
    span_bytes = b"\n".join(lines[start - 1 : end])
    return hashlib.sha256(span_bytes).hexdigest(), None


def expected_claim_sidecar(root: Path, page: Path) -> Path:
    wiki_rel = page.resolve().relative_to((root / "wiki").resolve())
    return root / CLAIMS_DIR / wiki_rel.with_suffix(".json")


def validate_claims(
    root: Path, nodes: list[Path], report: Report
) -> tuple[int, int, int]:
    claims_root = root / CLAIMS_DIR
    sidecar_files = sorted(claims_root.rglob("*.json")) if claims_root.is_dir() else []
    wiki_pages = {page.resolve() for page in wiki_page_set(root, nodes)}
    seen_pages: set[Path] = set()
    stale_by_page: dict[Path, list[str]] = {}
    claim_count = 0
    stale_claims = 0

    for sidecar in sidecar_files:
        sidecar_rel = relpath(sidecar, root)
        try:
            payload = json.loads(sidecar.read_text(encoding="utf-8-sig"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            report.error(sidecar_rel, f"invalid claims sidecar JSON: {exc}")
            continue
        if not isinstance(payload, dict):
            report.error(sidecar_rel, "claims sidecar must be a JSON object")
            continue

        page_ref = payload.get("page")
        if not isinstance(page_ref, str) or not page_ref.startswith("/wiki/"):
            report.error(sidecar_rel, "page must be a bundle-relative /wiki/... path")
            continue

        page_path, path_err = resolve_bundle_path(root, page_ref)
        if path_err is not None or page_path is None or not page_path.is_file():
            report.error(sidecar_rel, f"page target does not exist: {page_ref!r}")
            continue
        resolved_page = page_path.resolve()
        page_rel = relpath(resolved_page, root)
        if resolved_page in seen_pages:
            report.error(sidecar_rel, f"duplicate claims sidecar for {page_ref}")
            continue
        seen_pages.add(resolved_page)

        expected_sidecar = expected_claim_sidecar(root, resolved_page).resolve()
        if sidecar.resolve() != expected_sidecar:
            report.warning(
                sidecar_rel,
                f"sidecar path differs from convention {relpath(expected_sidecar, root)}",
            )

        frontmatter = read_frontmatter(resolved_page) or {}
        source_map: dict[str, str] = {}
        raw_sources = frontmatter.get("sources")
        if isinstance(raw_sources, list):
            for entry in raw_sources:
                if isinstance(entry, dict) and isinstance(entry.get("id"), str) and isinstance(entry.get("resource"), str):
                    source_map[entry["id"]] = entry["resource"]

        claims = payload.get("claims")
        if not isinstance(claims, list) or not claims:
            report.error(sidecar_rel, "claims must be a non-empty list")
            continue

        seen_ids: set[str] = set()
        for idx, claim in enumerate(claims, start=1):
            prefix = f"claims[{idx}]"
            if not isinstance(claim, dict):
                report.error(sidecar_rel, f"{prefix} must be an object")
                continue
            claim_count += 1
            claim_id = claim.get("id")
            if not isinstance(claim_id, str) or not claim_id.strip():
                report.error(sidecar_rel, f"{prefix}.id must be a non-empty string")
                claim_id = f"#{idx}"
            elif claim_id in seen_ids:
                report.error(sidecar_rel, f"duplicate claim id {claim_id!r}")
            else:
                seen_ids.add(claim_id)

            statement = claim.get("statement")
            if not isinstance(statement, str) or not statement.strip():
                report.error(sidecar_rel, f"{prefix}.statement must be a non-empty string")

            resource, start, end, span_err = parse_span(claim.get("span"))
            if span_err is not None or resource is None or start is None or end is None:
                report.error(sidecar_rel, f"{prefix} {span_err}")
                stale_by_page.setdefault(resolved_page, []).append(claim_id)
                stale_claims += 1
                continue
            if not resource.startswith("/_sources/"):
                report.error(sidecar_rel, f"{prefix}.span must point under /_sources/")
                stale_by_page.setdefault(resolved_page, []).append(claim_id)
                stale_claims += 1
                continue

            source_id = claim.get("source_id")
            if source_id is not None:
                if not isinstance(source_id, str) or source_id not in source_map:
                    report.error(
                        sidecar_rel,
                        f"{prefix}.source_id {source_id!r} missing from {page_ref} frontmatter sources[]",
                    )
                elif source_map[source_id] != resource:
                    report.error(
                        sidecar_rel,
                        f"{prefix}.source_id {source_id!r} points to {source_map[source_id]}, not {resource}",
                    )

            source_target, src_err = resolve_bundle_path(root, resource)
            if src_err is not None or source_target is None or not source_target.is_file():
                report.error(sidecar_rel, f"{prefix} source file not found: {resource}")
                stale_by_page.setdefault(resolved_page, []).append(claim_id)
                stale_claims += 1
                continue

            expected_hash = claim.get("span_sha256")
            if not isinstance(expected_hash, str) or SHA256_RE.fullmatch(expected_hash) is None:
                report.error(
                    sidecar_rel,
                    f"{prefix}.span_sha256 must be a 64-character hex SHA-256 digest",
                )
                stale_by_page.setdefault(resolved_page, []).append(claim_id)
                stale_claims += 1
                continue

            actual_hash, hash_err = compute_span_sha256(source_target, start, end)
            if hash_err is not None or actual_hash is None:
                report.error(
                    page_rel,
                    f"STALE: claim {claim_id!r} ({sidecar_rel}) {hash_err}",
                )
                stale_by_page.setdefault(resolved_page, []).append(claim_id)
                stale_claims += 1
            elif actual_hash != expected_hash.lower():
                report.error(
                    page_rel,
                    f"STALE: claim {claim_id!r} ({sidecar_rel}) span hash mismatch for "
                    f"{claim.get('span')} (expected {expected_hash.lower()}, found {actual_hash}); "
                    f"parent node is stale",
                )
                stale_by_page.setdefault(resolved_page, []).append(claim_id)
                stale_claims += 1
            elif str(claim.get("status", "valid")).lower() == "stale":
                report.error(
                    page_rel,
                    f"STALE: claim {claim_id!r} ({sidecar_rel}) is marked stale",
                )
                stale_by_page.setdefault(resolved_page, []).append(claim_id)
                stale_claims += 1

    for page in sorted(wiki_pages, key=lambda p: relpath(p, root)):
        page_rel = relpath(page, root)
        frontmatter = read_frontmatter(page)
        verified = frontmatter.get("verified") if frontmatter else None
        is_verified = isinstance(verified, list) and len(verified) > 0
        if page not in seen_pages:
            if is_verified:
                report.error(
                    page_rel,
                    "CLAIMS DISCIPLINE: verified canonical node has no .claims/ sidecar",
                )
            else:
                report.warning(page_rel, "missing .claims/ sidecar")
        elif is_verified and page in stale_by_page:
            bad = ", ".join(stale_by_page[page])
            report.error(
                page_rel,
                f"CLAIMS DISCIPLINE: node marked verified despite stale/mismatched claim(s): {bad}",
            )

    return len(sidecar_files), claim_count, stale_claims


def iter_nodes(root: Path):
    for directory in NODE_DIRS:
        base = root / directory
        if base.is_dir():
            for path in sorted(base.rglob("*.md")):
                if path.is_file():
                    yield path


def iter_link_docs(root: Path):
    seen: set[Path] = set()
    for directory in LINK_DIRS:
        base = root / directory
        if base.is_dir():
            for path in sorted(base.rglob("*.md")):
                if path.is_file() and path not in seen:
                    seen.add(path)
                    yield path
    for name in LINK_ROOT_DOCS:
        path = root / name
        if path.is_file() and path not in seen:
            seen.add(path)
            yield path


MAX_AGENTS_INSTRUCTIONS = 150
AGENTS_WHY_RE = re.compile(r"<!--\s*why:\s*\S.+?-->", re.DOTALL | re.IGNORECASE)
RULE_START_RE = re.compile(r"^\s*(?:\d+\.|-)\s+")
CLAUSE_SPLIT_RE = re.compile(r"(?:\.(?=\s|$)|;(?=\s|$))")


def validate_agents_budget(
    root: Path, report: Report, max_instructions: int = MAX_AGENTS_INSTRUCTIONS
) -> tuple[int, int]:
    """Enforce AGENTS.md hard <150 instruction ceiling and inline why-comments."""
    agents_path = root / "AGENTS.md"
    if not agents_path.is_file():
        return 0, 0
    text = agents_path.read_text(encoding="utf-8-sig")
    lines = text.splitlines()

    blocks: list[list[str]] = []
    cur: list[str] = []
    in_comment = False
    for raw in lines:
        stripped = raw.strip()
        if not stripped and not in_comment:
            if cur:
                blocks.append(cur)
                cur = []
            continue
        if stripped.startswith("#") and not in_comment:
            if cur:
                blocks.append(cur)
                cur = []
            continue
        if not in_comment and cur and RULE_START_RE.match(raw):
            blocks.append(cur)
            cur = [raw]
        else:
            cur.append(raw)
        if "<!--" in stripped:
            in_comment = True
        if "-->" in stripped:
            in_comment = False
            if any("<!--" in ln and "why:" in ln.lower() for ln in cur):
                blocks.append(cur)
                cur = []
    if cur:
        blocks.append(cur)

    rule_count = 0
    instruction_count = 0
    for block in blocks:
        block_text = "\n".join(block)
        clean_text = re.sub(r"<!--.*?-->", "", block_text, flags=re.DOTALL).strip()
        if not clean_text:
            continue
        rule_count += 1
        if not AGENTS_WHY_RE.search(block_text):
            report.error(
                "AGENTS.md",
                f"rule missing inline '<!-- why: ... -->' comment: {clean_text.splitlines()[0][:60]!r}",
            )
        clauses = [c.strip() for c in CLAUSE_SPLIT_RE.split(clean_text) if c.strip()]
        instruction_count += max(1, len(clauses))

    if instruction_count >= max_instructions:
        report.error(
            "AGENTS.md",
            f"instruction budget exceeded: {instruction_count} instructions (hard ceiling < {max_instructions})",
        )
    elif instruction_count >= int(max_instructions * 0.85):
        report.warning(
            "AGENTS.md",
            f"instruction count {instruction_count} is nearing hard ceiling {max_instructions}",
        )
    return instruction_count, rule_count


def check_structure(root: Path, report: Report) -> None:
    for relative in REQUIRED_PATHS:
        if not (root / relative).exists():
            report.error("(structure)", f"missing required path: {relative}")


def infer_vault_root_for_file(file_path: Path, explicit_root: Path | None = None) -> Path:
    """Infer the vault root containing file_path when --root is not explicitly pinned."""
    resolved_file = file_path.resolve()
    if explicit_root is not None:
        resolved_root = explicit_root.resolve()
        try:
            resolved_file.relative_to(resolved_root)
            if (resolved_root / "wiki").is_dir() or (resolved_root / "schema").is_dir():
                return resolved_root
        except ValueError:
            pass

    for parent in resolved_file.parents:
        if parent.name in ("wiki", "research"):
            candidate = parent.parent
            if (candidate / "wiki").is_dir() or (candidate / "schema").is_dir() or candidate.name == "engram":
                return candidate
        if (parent / "schema" / "engram.yaml").is_file() or (
            (parent / "wiki").is_dir() and (parent / "_sources").is_dir()
        ):
            return parent
    return (explicit_root or DEFAULT_ROOT).resolve()


def validate_single_file(
    file_path: Path,
    root: Path | None = None,
    now: datetime | None = None,
) -> tuple[int, Report, dict[str, Any]]:
    """Fast single-file validation (<150ms, zero Neo4j/qmd dependencies)."""
    resolved_file = file_path.resolve()
    resolved_root = infer_vault_root_for_file(resolved_file, root)
    check_now = now or datetime.now(timezone.utc)
    report = Report()

    if not resolved_file.is_file():
        report.error(relpath(resolved_file, resolved_root), "file not found")
        return 2, report, {"file": str(resolved_file), "root": str(resolved_root), "errors": report.errors, "warnings": [], "passed": False}

    rel = relpath(resolved_file, resolved_root)
    compiled_schema = load_compiled_schema(resolved_root)
    source_refs = 0
    edge_refs = 0
    if rel.startswith(("wiki/", "research/")):
        source_refs, edge_refs = validate_node(
            resolved_file, resolved_root, report, check_now, compiled_schema
        )
    link_count = validate_links(resolved_file, resolved_root, report)
    open_conflicts = validate_conflicts(resolved_file, resolved_root, report)

    claims_checked = 0
    stale_claims = 0
    if rel.startswith("wiki/"):
        sidecar = expected_claim_sidecar(resolved_root, resolved_file)
        fm = read_frontmatter(resolved_file) or {}
        verified = fm.get("verified")
        is_verified = isinstance(verified, list) and len(verified) > 0
        if sidecar.is_file():
            sidecar_rel = relpath(sidecar, resolved_root)
            try:
                payload = json.loads(sidecar.read_text(encoding="utf-8-sig"))
                for idx, claim in enumerate(payload.get("claims") or [], start=1):
                    claims_checked += 1
                    res, start, end, serr = parse_span(claim.get("span"))
                    if serr or res is None or start is None or end is None:
                        report.error(sidecar_rel, f"claims[{idx}] {serr}")
                        stale_claims += 1
                        continue
                    src_target, src_err = resolve_bundle_path(resolved_root, res)
                    if src_err or src_target is None or not src_target.is_file():
                        report.error(sidecar_rel, f"claims[{idx}] source file not found: {res}")
                        stale_claims += 1
                        continue
                    actual, herr = compute_span_sha256(src_target, start, end)
                    expected = str(claim.get("span_sha256", "")).lower()
                    if herr or actual != expected:
                        report.error(
                            rel,
                            f"STALE: claim {claim.get('id')!r} ({sidecar_rel}) span hash mismatch for {claim.get('span')}",
                        )
                        stale_claims += 1
            except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
                report.error(sidecar_rel, f"invalid claims sidecar JSON: {exc}")
        elif is_verified:
            report.error(rel, "CLAIMS DISCIPLINE: verified canonical node has no .claims/ sidecar")

    summary = {
        "file": f"/{rel}",
        "root": str(resolved_root),
        "bundle_links": link_count,
        "typed_edges": edge_refs,
        "source_refs": source_refs,
        "claims": claims_checked,
        "stale_claims": stale_claims,
        "open_conflicts": open_conflicts,
        "errors": [{"path": p, "message": m} for p, m in sorted(report.errors)],
        "warnings": [{"path": p, "message": m} for p, m in sorted(report.warnings)],
        "passed": len(report.errors) == 0,
    }
    return (1 if report.errors else 0), report, summary


def validate_vault(
    root: Path,
    now: datetime | None = None,
    log_metrics: bool = False,
) -> tuple[int, Report, dict[str, Any]]:
    resolved_root = root.resolve()
    check_now = now or datetime.now(timezone.utc)
    report = Report()
    check_structure(resolved_root, report)
    compiled_schema = load_compiled_schema(resolved_root)
    if compiled_schema is None:
        report.error("(schema)", "missing or invalid schema/engram.schema.json")

    nodes = list(iter_nodes(resolved_root))
    source_refs = 0
    edge_refs = 0
    for path in nodes:
        page_sources, page_edges = validate_node(
            path, resolved_root, report, check_now, compiled_schema
        )
        source_refs += page_sources
        edge_refs += page_edges

    link_docs = list(iter_link_docs(resolved_root))
    link_count = 0
    for path in link_docs:
        link_count += validate_links(path, resolved_root, report)

    orphans, duplicate_groups, open_conflicts = validate_hygiene(
        resolved_root, nodes, link_docs, report
    )
    sidecar_count, claim_count, stale_claims = validate_claims(
        resolved_root, nodes, report
    )
    agents_instructions, agents_rules = validate_agents_budget(resolved_root, report)
    stale_count = sum(1 for _, msg in report.errors if msg.startswith("STALE:"))

    summary = {
        "root": str(resolved_root),
        "nodes": len(nodes),
        "link_docs": len(link_docs),
        "bundle_links": link_count,
        "typed_edges": edge_refs,
        "source_refs": source_refs,
        "sidecars": sidecar_count,
        "claims": claim_count,
        "stale_claims": stale_claims,
        "orphans": orphans,
        "duplicate_groups": duplicate_groups,
        "open_conflicts": open_conflicts,
        "agents_instructions": agents_instructions,
        "agents_rules": agents_rules,
        "stale_findings": stale_count,
        "errors": [{"path": p, "message": m} for p, m in sorted(report.errors)],
        "warnings": [{"path": p, "message": m} for p, m in sorted(report.warnings)],
        "passed": len(report.errors) == 0,
    }

    if log_metrics:
        try:
            staleness_rate = round(stale_claims / claim_count, 4) if claim_count else 0.0
            log_metric(
                resolved_root,
                "claim_staleness_rate",
                total_claims=claim_count,
                stale_claims=stale_claims,
                claim_staleness_rate=staleness_rate,
                quarantined_write_count=count_quarantined(resolved_root),
                errors=len(report.errors),
                warnings=len(report.warnings),
            )
        except Exception:
            pass

    exit_code = 1 if report.errors else 0
    return exit_code, report, summary


def add_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--root",
        type=Path,
        default=DEFAULT_ROOT,
        help="engram vault root (default: current directory)",
    )
    parser.add_argument(
        "--file",
        type=Path,
        default=None,
        help="Validate a single Markdown file under wiki/ or research/ (fast path)",
    )
    parser.add_argument(
        "--now",
        help="ISO-8601 timestamp override for deterministic staleness checks",
    )
    parser.add_argument(
        "--log-metrics",
        action="store_true",
        help="Append claim staleness rate telemetry to metrics.jsonl",
    )
    parser.add_argument("--json", action="store_true", help="Emit JSON report")


def run(args: argparse.Namespace) -> int:
    if args.now:
        now = parse_time(args.now)
        if now is None:
            print(f"engram validation: invalid --now value: {args.now}", file=sys.stderr)
            return 2
    else:
        now = datetime.now(timezone.utc)

    if getattr(args, "file", None) is not None:
        explicit_root = args.root if str(args.root) != "." else None
        exit_code, report, summary = validate_single_file(
            args.file, root=explicit_root, now=now
        )
        if getattr(args, "json", False):
            print(json.dumps(summary, indent=2))
            return exit_code
        for path, message in sorted(report.errors):
            print(f"ERROR {path}: {message}")
        for path, message in sorted(report.warnings):
            print(f"WARN  {path}: {message}")
        status_label = "PASS" if exit_code == 0 else "FAIL"
        print(
            f"{status_label} ({summary['file']}): {len(report.errors)} error(s), "
            f"{len(report.warnings)} warning(s)"
        )
        return exit_code

    root = args.root.resolve()
    if not root.is_dir():
        print(f"engram validation: root not found: {root}", file=sys.stderr)
        return 2

    exit_code, report, summary = validate_vault(
        root, now=now, log_metrics=args.log_metrics
    )

    if getattr(args, "json", False):
        print(json.dumps(summary, indent=2))
        return exit_code

    for path, message in sorted(report.errors):
        print(f"ERROR {path}: {message}")
    for path, message in sorted(report.warnings):
        print(f"WARN  {path}: {message}")

    print(
        f"engram validation: {summary['nodes']} node(s), {summary['link_docs']} link document(s), "
        f"{summary['bundle_links']} bundle link(s), {summary['typed_edges']} typed edge(s), "
        f"{summary['source_refs']} source reference(s)"
    )
    print(
        f"engram claims: {summary['sidecars']} sidecar(s), {summary['claims']} claim(s), "
        f"{summary['stale_claims']} stale claim(s)"
    )
    print(
        f"engram hygiene: {summary['orphans']} orphan(s), {summary['duplicate_groups']} duplicate "
        f"group(s), {summary['open_conflicts']} open conflict(s)"
    )
    print(
        f"engram agents: {summary['agents_instructions']}/{MAX_AGENTS_INSTRUCTIONS} instructions "
        f"({summary['agents_rules']} rule block(s))"
    )
    if summary["stale_findings"]:
        print(f"STALE: {summary['stale_findings']} stale finding(s)")

    if report.errors:
        print(
            f"FAIL: {len(report.errors)} error(s), {len(report.warnings)} warning(s)"
        )
        return 1
    print(f"PASS: 0 errors, {len(report.warnings)} warning(s)")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Validate the engram Markdown knowledge graph."
    )
    add_arguments(parser)
    return run(parser.parse_args(argv))


if __name__ == "__main__":
    raise SystemExit(main())
