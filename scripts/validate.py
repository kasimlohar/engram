#!/usr/bin/env python3
"""Deterministic validator for the engram Markdown knowledge graph.

Checks:
1. Every research/ and wiki/ page has parseable OKF v0.2 frontmatter with
   the required fields and valid value shapes.
2. Every bundle-relative Markdown link resolves to a file inside engram/.
3. Every typed-edge target (depends_on, supersedes, contradicts, related)
   resolves to a file inside engram/.
4. Every sources[].sha256 matches the current hash of its /_sources/ file.
5. Every page past stale_after is reported as STALE and fails the run.
6. Every wiki/ page with zero incoming bundle links or typed edges is
   reported as an orphan.
7. Candidate duplicate wiki/ pages are reported when normalized filenames,
   titles, or aliases collide.
8. Open `> CONFLICT:` callouts without a `Resolution:` line are reported.

Zero third-party dependencies. Exits 0 only when no errors are found.
Warnings (empty source lists, unused sources, non-bundle relative links,
duplicate edge targets, non-Markdown edge targets, and hygiene findings) do
not fail the run.

Scope notes:
- Link checks cover research/, wiki/, AGENTS.md, and log.md. _sources/ is
  immutable raw input (arbitrary links allowed) and _archive/ is historical.
- Frontmatter and staleness checks cover research/ and wiki/ only.
- Hygiene checks cover canonical pages under wiki/ only.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from datetime import date, datetime, timezone
from pathlib import Path
from urllib.parse import unquote

DEFAULT_ROOT = Path(__file__).resolve().parent.parent
NODE_DIRS = ("research", "wiki")
LINK_DIRS = ("research", "wiki")
LINK_ROOT_DOCS = ("AGENTS.md", "log.md")
STATUSES = {"draft", "stable", "deprecated", "archived"}
REQUIRED_FIELDS = ("type", "title", "status", "generated", "stale_after", "sources")
EDGE_FIELDS = ("depends_on", "supersedes", "contradicts", "related")
REQUIRED_PATHS = (
    "_sources",
    "research",
    "wiki",
    "wiki/concepts",
    "wiki/entities",
    "wiki/decisions",
    "wiki/mocs",
    "_archive",
    "scripts",
    "scripts/validate.py",
    "scripts/reindex.sh",
    "scripts/git-hooks/post-commit",
    "AGENTS.md",
    "log.md",
)

# Keys are deliberately limited to the schema's shape. YAML allows more, but
# accepting every YAML construct would make a zero-dependency parser unsafe.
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
        return path.resolve().relative_to(root).as_posix()
    except (OSError, ValueError):
        return str(path)


def split_frontmatter(text: str) -> tuple[str | None, str]:
    if text.startswith("﻿"):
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
    candidate = (root / cleaned.lstrip("/")).resolve()
    try:
        candidate.relative_to(root)
    except ValueError:
        return None, "escapes the engram bundle root"
    return candidate, None


def strip_code(text: str) -> str:
    text = FENCED_CODE_RE.sub("", text)
    return INLINE_CODE_RE.sub("", text)


def validate_edges(
    frontmatter: dict[str, object], root: Path, report: Report, rel: str
) -> int:
    """Check that every typed-edge target is a bundle-relative file.

    Edge semantics (cycles, symmetry, contradiction resolution) are out of
    scope; this gate only prevents dangling graph references.
    """
    count = 0
    for field in EDGE_FIELDS:
        if field not in frontmatter:
            continue
        targets = frontmatter[field]
        if not isinstance(targets, list):
            report.error(rel, f"{field} must be a list of bundle-relative paths")
            continue
        seen: set[str] = set()
        for number, target in enumerate(targets, start=1):
            prefix = f"{field}[{number}]"
            if not isinstance(target, str) or not target.strip():
                report.error(rel, f"{prefix} must be a non-empty bundle-relative path")
                continue
            target = target.strip()
            count += 1
            if target in seen:
                report.warning(rel, f"{prefix} duplicates {target!r}")
                continue
            seen.add(target)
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


def validate_node(
    path: Path, root: Path, report: Report, now: datetime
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
    """Best-effort frontmatter read for graph checks.

    Parse errors are reported by validate_node; hygiene passes skip malformed
    pages rather than emitting the same failure twice.
    """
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
    """Count incoming bundle links and typed edges for each wiki page."""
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
        for field in EDGE_FIELDS:
            targets = frontmatter.get(field)
            if not isinstance(targets, list):
                continue
            for target in targets:
                if not isinstance(target, str) or not target.strip().startswith("/"):
                    continue
                resolved, path_error = resolve_bundle_path(root, target.strip())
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
    """Normalized filename, title, and alias keys for duplicate candidates."""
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
    """Report CONFLICT callouts that do not carry a Resolution: line."""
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
    """Report orphans, duplicate candidates, and unresolved conflicts."""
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


def check_structure(root: Path, report: Report) -> None:
    for relative in REQUIRED_PATHS:
        if not (root / relative).exists():
            report.error("(structure)", f"missing required path: {relative}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Validate the engram Markdown knowledge graph."
    )
    parser.add_argument(
        "--root",
        type=Path,
        default=DEFAULT_ROOT,
        help="engram bundle root (default: parent of scripts/)",
    )
    parser.add_argument(
        "--now",
        help="ISO-8601 timestamp override for deterministic staleness checks",
    )
    args = parser.parse_args(argv)

    root = args.root.resolve()
    if not root.is_dir():
        print(f"engram validation: root not found: {root}", file=sys.stderr)
        return 2

    if args.now:
        now = parse_time(args.now)
        if now is None:
            print(f"engram validation: invalid --now value: {args.now}", file=sys.stderr)
            return 2
    else:
        now = datetime.now(timezone.utc)

    report = Report()
    check_structure(root, report)

    nodes = list(iter_nodes(root))
    source_refs = 0
    edge_refs = 0
    for path in nodes:
        page_sources, page_edges = validate_node(path, root, report, now)
        source_refs += page_sources
        edge_refs += page_edges

    link_docs = list(iter_link_docs(root))
    link_count = 0
    for path in link_docs:
        link_count += validate_links(path, root, report)

    orphans, duplicate_groups, open_conflicts = validate_hygiene(
        root, nodes, link_docs, report
    )

    for path, message in sorted(report.errors):
        print(f"ERROR {path}: {message}")
    for path, message in sorted(report.warnings):
        print(f"WARN  {path}: {message}")

    stale_count = sum(1 for _, message in report.errors if message.startswith("STALE:"))
    print(
        f"engram validation: {len(nodes)} node(s), {len(link_docs)} link document(s), "
        f"{link_count} bundle link(s), {edge_refs} typed edge(s), "
        f"{source_refs} source reference(s)"
    )
    print(
        f"engram hygiene: {orphans} orphan(s), {duplicate_groups} duplicate "
        f"group(s), {open_conflicts} open conflict(s)"
    )
    if stale_count:
        print(f"STALE: {stale_count} page(s) past stale_after")

    if report.errors:
        print(
            f"FAIL: {len(report.errors)} error(s), {len(report.warnings)} warning(s)"
        )
        return 1
    print(f"PASS: 0 errors, {len(report.warnings)} warning(s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
