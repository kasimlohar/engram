#!/usr/bin/env python3
"""Deterministic, zero-LLM Markdown-to-Neo4j graph projection sync for engram.

Reads Git-tracked Markdown from wiki/ and research/ and projects:
- :Document nodes (keyed by bundle-relative path)
- :Section nodes (keyed by <doc_path>#<slug>) connected via :HAS_SECTION
- :Source and :Resource nodes for /_sources/ and root bundle targets
- :LINKS_TO relationships from standard bundle-relative Markdown links
- :CITES relationships from [^id] footnote references matched to sources[]
- :DEPENDS_ON, :SUPERSEDES, :CONTRADICTS, :RELATED, :SAME_AS, :DIFFERENT_FROM
  relationships from YAML frontmatter with optional valid_from / valid_to
"""

from __future__ import annotations

import argparse
import hashlib
import re
import sys
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from neo4j_client import Neo4jClient, Neo4jError
import validate as v

EDGE_REL_MAP = {
    "depends_on": "DEPENDS_ON",
    "supersedes": "SUPERSEDES",
    "contradicts": "CONTRADICTS",
    "related": "RELATED",
    "same_as": "SAME_AS",
    "different_from": "DIFFERENT_FROM",
}
HEADING_RE = re.compile(r"^(#{1,6})[ \t]+(.+?)[ \t]*#*[ \t]*$")
SLUG_STRIP_RE = re.compile(r"[^a-z0-9\s-]")
SLUG_SPACE_RE = re.compile(r"[\s-]+")


def slugify_heading(text: str, seen: dict[str, int]) -> str:
    cleaned = SLUG_STRIP_RE.sub("", text.casefold()).strip()
    slug = SLUG_SPACE_RE.sub("-", cleaned).strip("-") or "section"
    count = seen.get(slug, 0)
    seen[slug] = count + 1
    return slug if count == 0 else f"{slug}-{count + 1}"


def extract_sections(doc_path: str, text: str) -> list[dict[str, Any]]:
    """Extract Markdown headings outside fenced code blocks with line ranges."""
    yaml_text, body = v.split_frontmatter(text)
    line_offset = (
        text[: len(text) - len(body)].count("\n") if yaml_text is not None else 0
    )
    lines = body.splitlines()
    raw_headings: list[tuple[int, int, str]] = []
    in_fence = False
    for idx, line in enumerate(lines):
        stripped = line.lstrip()
        if stripped.startswith(("```", "~~~")):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        match = HEADING_RE.match(line)
        if match:
            level = len(match.group(1))
            heading = match.group(2).strip()
            raw_headings.append((line_offset + idx + 1, level, heading))

    total_lines = line_offset + len(lines)
    seen_slugs: dict[str, int] = {}
    sections: list[dict[str, Any]] = []
    for order, (line_start, level, heading) in enumerate(raw_headings, start=1):
        slug = slugify_heading(heading, seen_slugs)
        line_end = (
            raw_headings[order][0] - 1 if order < len(raw_headings) else total_lines
        )
        sections.append(
            {
                "path": f"{doc_path}#{slug}",
                "doc_path": doc_path,
                "heading": heading,
                "level": level,
                "order": order,
                "line_start": line_start,
                "line_end": max(line_start, line_end),
            }
        )
    return sections


def parse_document(path: Path, root: Path) -> dict[str, Any]:
    """Parse one wiki/ or research/ Markdown file into graph-ready metadata."""
    rel = v.relpath(path, root)
    bundle_path = f"/{rel}"
    zone = rel.split("/", 1)[0]
    raw_bytes = path.read_bytes()
    content_sha256 = hashlib.sha256(raw_bytes).hexdigest()
    text = raw_bytes.decode("utf-8-sig")

    yaml_text, body = v.split_frontmatter(text)
    fm = v.parse_yaml(yaml_text) if yaml_text is not None else {}
    if not isinstance(fm, dict):
        fm = {}

    generated = fm.get("generated") if isinstance(fm.get("generated"), dict) else {}
    raw_aliases = fm.get("aliases")
    if isinstance(raw_aliases, str):
        aliases = [raw_aliases.strip()] if raw_aliases.strip() else []
    elif isinstance(raw_aliases, list):
        aliases = [str(a).strip() for a in raw_aliases if isinstance(a, str) and a.strip()]
    else:
        aliases = []

    sources_by_id: dict[str, dict[str, str]] = {}
    raw_sources = fm.get("sources")
    if isinstance(raw_sources, list):
        for entry in raw_sources:
            if not isinstance(entry, dict):
                continue
            sid = entry.get("id")
            res = entry.get("resource")
            sha = entry.get("sha256")
            if isinstance(sid, str) and sid.strip() and isinstance(res, str) and res.strip():
                sources_by_id[sid.strip()] = {
                    "id": sid.strip(),
                    "resource": res.strip(),
                    "sha256": str(sha).strip() if isinstance(sha, str) else "",
                }

    cleaned_body = v.strip_code(body)
    links: list[dict[str, str]] = []
    seen_links: set[tuple[str, str]] = set()
    for match in v.LINK_RE.finditer(cleaned_body):
        dest = match.group(1).strip()
        if dest.startswith("<") and dest.endswith(">"):
            dest = dest[1:-1].strip()
        if (
            not dest
            or dest.startswith("#")
            or dest.startswith("//")
            or v.SCHEME_RE.match(dest)
            or not dest.startswith("/")
        ):
            continue
        target_part, _, fragment = dest.partition("#")
        target_part = target_part.split("?", 1)[0]
        resolved, err = v.resolve_bundle_path(root, target_part)
        if err is not None or resolved is None or not resolved.is_file():
            continue
        norm_target = f"/{v.relpath(resolved, root)}"
        key = (norm_target, fragment)
        if key not in seen_links:
            seen_links.add(key)
            links.append({"target": norm_target, "fragment": fragment})

    citations: list[dict[str, str]] = []
    seen_cites: set[str] = set()
    for ref_id in v.FOOTNOTE_REF_RE.findall(cleaned_body):
        if ref_id in sources_by_id and ref_id not in seen_cites:
            seen_cites.add(ref_id)
            citations.append(sources_by_id[ref_id])

    typed_edges: list[dict[str, Any]] = []
    for field, target, valid_from, valid_to in v.iter_frontmatter_edges(fm):
        resolved, err = v.resolve_bundle_path(root, target)
        if err is not None or resolved is None or not resolved.is_file():
            continue
        norm_target = f"/{v.relpath(resolved, root)}"
        typed_edges.append(
            {
                "rel_type": EDGE_REL_MAP[field],
                "target": norm_target,
                "valid_from": valid_from,
                "valid_to": valid_to,
            }
        )

    raw_acl = fm.get("acl")
    if isinstance(raw_acl, list):
        acl = [str(r).strip() for r in raw_acl if isinstance(r, str) and r.strip()]
    elif isinstance(raw_acl, str) and raw_acl.strip():
        acl = [raw_acl.strip()]
    else:
        acl = []

    return {
        "path": bundle_path,
        "zone": zone,
        "type": str(fm.get("type") or ""),
        "title": str(fm.get("title") or path.stem),
        "status": str(fm.get("status") or ""),
        "trust_tier": str(fm.get("trust_tier") or "untrusted"),
        "tenant": str(fm.get("tenant") or "default"),
        "acl": acl,
        "generated_by": str(generated.get("by") or ""),
        "generated_at": str(generated.get("at") or ""),
        "stale_after": str(fm.get("stale_after") or ""),
        "valid_from": str(fm["valid_from"]) if fm.get("valid_from") is not None else None,
        "valid_to": str(fm["valid_to"]) if fm.get("valid_to") is not None else None,
        "aliases": aliases,
        "content_sha256": content_sha256,
        "sections": extract_sections(bundle_path, text),
        "links": links,
        "citations": citations,
        "typed_edges": typed_edges,
    }


def ensure_schema(client: Neo4jClient) -> None:
    constraints = [
        "CREATE CONSTRAINT engram_doc_path IF NOT EXISTS FOR (d:Document) REQUIRE d.path IS UNIQUE",
        "CREATE CONSTRAINT engram_sec_path IF NOT EXISTS FOR (s:Section) REQUIRE s.path IS UNIQUE",
        "CREATE CONSTRAINT engram_src_path IF NOT EXISTS FOR (s:Source) REQUIRE s.path IS UNIQUE",
        "CREATE CONSTRAINT engram_res_path IF NOT EXISTS FOR (r:Resource) REQUIRE r.path IS UNIQUE",
        "CREATE INDEX engram_doc_tenant IF NOT EXISTS FOR (d:Document) ON (d.tenant)",
    ]
    client.run_batch([(stmt, None) for stmt in constraints])


def _target_label(target_path: str) -> str:
    if target_path.startswith("/wiki/") or target_path.startswith("/research/"):
        return "Document"
    if target_path.startswith("/_sources/"):
        return "Source"
    return "Resource"


def sync(root: Path, client: Neo4jClient, full: bool = False) -> dict[str, int]:
    ensure_schema(client)

    docs = [parse_document(p, root) for p in v.iter_nodes(root)]
    docs_by_path = {doc["path"]: doc for doc in docs}

    if full:
        client.query("MATCH (n) DETACH DELETE n")
        existing_hashes: dict[str, str] = {}
    else:
        rows = client.query(
            "MATCH (d:Document) RETURN d.path AS path, d.content_sha256 AS sha"
        )
        existing_hashes = {
            row["path"]: row["sha"] or "" for row in rows if row.get("path")
        }

    deleted_paths = sorted(set(existing_hashes) - set(docs_by_path))
    changed_docs = [
        doc
        for doc in docs
        if full or existing_hashes.get(doc["path"]) != doc["content_sha256"]
    ]
    unchanged_count = len(docs) - len(changed_docs)

    if deleted_paths:
        client.query(
            """
            UNWIND $paths AS p
            MATCH (d:Document {path: p})
            OPTIONAL MATCH (d)-[:HAS_SECTION]->(s:Section)
            DETACH DELETE s, d
            """,
            {"paths": deleted_paths},
        )

    if changed_docs:
        # 1. Upsert all changed/new :Document nodes first so edge targets resolve.
        client.query(
            """
            UNWIND $docs AS doc
            MERGE (d:Document {path: doc.path})
            SET d.zone = doc.zone,
                d.type = doc.type,
                d.title = doc.title,
                d.status = doc.status,
                d.trust_tier = doc.trust_tier,
                d.tenant = doc.tenant,
                d.acl = doc.acl,
                d.generated_by = doc.generated_by,
                d.generated_at = doc.generated_at,
                d.stale_after = doc.stale_after,
                d.valid_from = doc.valid_from,
                d.valid_to = doc.valid_to,
                d.aliases = doc.aliases,
                d.content_sha256 = doc.content_sha256
            """,
            {
                "docs": [
                    {
                        k: doc[k]
                        for k in (
                            "path",
                            "zone",
                            "type",
                            "title",
                            "status",
                            "trust_tier",
                            "tenant",
                            "acl",
                            "generated_by",
                            "generated_at",
                            "stale_after",
                            "valid_from",
                            "valid_to",
                            "aliases",
                            "content_sha256",
                        )
                    }
                    for doc in changed_docs
                ]
            },
        )
        # Partition Neo4j labels by tenant namespace (:Tenant_<tenant>).
        docs_by_tenant: dict[str, list[str]] = {}
        for doc in changed_docs:
            t_slug = re.sub(r"[^a-zA-Z0-9_]", "_", doc["tenant"]) or "default"
            docs_by_tenant.setdefault(t_slug, []).append(doc["path"])
        for t_slug, paths in docs_by_tenant.items():
            client.query(
                f"UNWIND $paths AS p MATCH (d:Document {{path: p}}) SET d:Tenant_{t_slug}",
                {"paths": paths},
            )

        # 2. Clear previous sections and outgoing relationships for changed docs.
        changed_paths = [doc["path"] for doc in changed_docs]
        client.query(
            """
            UNWIND $paths AS p
            MATCH (d:Document {path: p})
            OPTIONAL MATCH (d)-[:HAS_SECTION]->(s:Section)
            DETACH DELETE s
            WITH d
            MATCH (d)-[r]->()
            DELETE r
            """,
            {"paths": changed_paths},
        )

        # 3. Recreate :Section nodes and :HAS_SECTION edges.
        all_sections = [sec for doc in changed_docs for sec in doc["sections"]]
        if all_sections:
            client.query(
                """
                UNWIND $sections AS sec
                MATCH (d:Document {path: sec.doc_path})
                MERGE (s:Section {path: sec.path})
                SET s.doc_path = sec.doc_path,
                    s.heading = sec.heading,
                    s.level = sec.level,
                    s.order = sec.order,
                    s.line_start = sec.line_start,
                    s.line_end = sec.line_end
                MERGE (d)-[r:HAS_SECTION]->(s)
                SET r.order = sec.order
                """,
                {"sections": all_sections},
            )

        # 4. Recreate :LINKS_TO edges grouped by target node label.
        links_by_label: dict[str, list[dict[str, str]]] = {
            "Document": [],
            "Source": [],
            "Resource": [],
        }
        for doc in changed_docs:
            for link in doc["links"]:
                label = _target_label(link["target"])
                links_by_label[label].append(
                    {
                        "src": doc["path"],
                        "dst": link["target"],
                        "fragment": link["fragment"],
                    }
                )
        for label, rows in links_by_label.items():
            if not rows:
                continue
            client.query(
                f"""
                UNWIND $rows AS row
                MATCH (a:Document {{path: row.src}})
                MERGE (b:{label} {{path: row.dst}})
                MERGE (a)-[r:LINKS_TO]->(b)
                SET r.fragment = CASE WHEN row.fragment = '' THEN null ELSE row.fragment END
                """,
                {"rows": rows},
            )

        # 5. Recreate :CITES edges to :Source nodes.
        cite_rows = [
            {
                "src": doc["path"],
                "dst": cite["resource"],
                "source_id": cite["id"],
                "sha256": cite["sha256"],
            }
            for doc in changed_docs
            for cite in doc["citations"]
        ]
        if cite_rows:
            client.query(
                """
                UNWIND $rows AS row
                MATCH (a:Document {path: row.src})
                MERGE (s:Source {path: row.dst})
                SET s.sha256 = CASE WHEN row.sha256 = '' THEN s.sha256 ELSE row.sha256 END
                MERGE (a)-[r:CITES {source_id: row.source_id}]->(s)
                SET r.sha256 = CASE WHEN row.sha256 = '' THEN null ELSE row.sha256 END
                """,
                {"rows": cite_rows},
            )

        # 6. Recreate typed frontmatter relationships grouped by rel_type + target label.
        edges_by_kind: dict[tuple[str, str], list[dict[str, Any]]] = {}
        for doc in changed_docs:
            for edge in doc["typed_edges"]:
                label = _target_label(edge["target"])
                edges_by_kind.setdefault((edge["rel_type"], label), []).append(
                    {
                        "src": doc["path"],
                        "dst": edge["target"],
                        "valid_from": edge["valid_from"],
                        "valid_to": edge["valid_to"],
                    }
                )
        for (rel_type, label), rows in edges_by_kind.items():
            client.query(
                f"""
                UNWIND $rows AS row
                MATCH (a:Document {{path: row.src}})
                MERGE (b:{label} {{path: row.dst}})
                CREATE (a)-[r:{rel_type}]->(b)
                SET r.valid_from = row.valid_from,
                    r.valid_to = row.valid_to
                """,
                {"rows": rows},
            )

    # Prune dangling :Source / :Resource nodes that are no longer referenced.
    client.query(
        """
        MATCH (n)
        WHERE (n:Source OR n:Resource) AND NOT (n)--()
        DELETE n
        """
    )

    counts = client.query(
        """
        MATCH (d:Document) WITH count(d) AS docs
        OPTIONAL MATCH (s:Section) WITH docs, count(s) AS secs
        OPTIONAL MATCH (src:Source) WITH docs, secs, count(src) AS srcs
        OPTIONAL MATCH ()-[r]->()
        RETURN docs, secs, srcs, count(r) AS rels
        """
    )[0]
    return {
        "synced_docs": len(changed_docs),
        "unchanged_docs": unchanged_count,
        "deleted_docs": len(deleted_paths),
        "total_docs": int(counts["docs"]),
        "total_sections": int(counts["secs"]),
        "total_sources": int(counts["srcs"]),
        "total_rels": int(counts["rels"]),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Sync engram Markdown graph deterministically into Neo4j."
    )
    parser.add_argument(
        "--root",
        type=Path,
        default=v.DEFAULT_ROOT,
        help="engram bundle root (default: parent of scripts/)",
    )
    parser.add_argument(
        "--full",
        action="store_true",
        help="clear and rebuild the entire derived Neo4j projection",
    )
    args = parser.parse_args(argv)

    root = args.root.resolve()
    if not root.is_dir():
        print(f"sync_graph: root not found: {root}", file=sys.stderr)
        return 2

    client = Neo4jClient()
    try:
        stats = sync(root, client, full=args.full)
    except Neo4jError as exc:
        print(f"sync_graph: {exc}", file=sys.stderr)
        return 1

    mode = "full" if args.full else "incremental"
    print(
        f"engram graph sync ({mode}): synced={stats['synced_docs']}, "
        f"unchanged={stats['unchanged_docs']}, deleted={stats['deleted_docs']} | "
        f"graph: {stats['total_docs']} Document(s), {stats['total_sections']} Section(s), "
        f"{stats['total_sources']} Source(s), {stats['total_rels']} relationship(s)"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
