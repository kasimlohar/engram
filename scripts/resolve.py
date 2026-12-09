#!/usr/bin/env python3
"""Graph-assisted entity resolution for engram using typed-neighbor Jaccard overlap.

Three-band policy:
  - High confidence (>= 0.75): Flag for human-approved merge (aliases + rewire)
  - Medium confidence (0.40 .. 0.75): Propose same_as frontmatter link
  - Low confidence (< 0.40) / hard veto: Record different_from frontmatter edge
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import sys
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from neo4j_client import Neo4jClient, Neo4jError
import sync_graph as sg
import validate as v

HIGH_THRESHOLD = 0.75
MEDIUM_THRESHOLD = 0.40
STOPWORDS = {"a", "an", "and", "as", "at", "by", "for", "from", "in", "of", "on", "or", "the", "to", "with"}
DECISION_NUM_RE = re.compile(r"^(\d{4})-")


def _tokenize_name(value: str) -> set[str]:
    cleaned = re.sub(r"[^a-z0-9\s]+", " ", value.casefold())
    return {tok for tok in cleaned.split() if len(tok) >= 2 and tok not in STOPWORDS}


def _load_graph_from_markdown(root: Path) -> dict[str, dict[str, Any]]:
    nodes: dict[str, dict[str, Any]] = {}
    for path in v.iter_nodes(root):
        rel = v.relpath(path, root)
        if not rel.startswith("wiki/"):
            continue
        doc = sg.parse_document(path, root)
        fm = v.read_frontmatter(path) or {}
        id_keys = set(v.identity_keys(path, fm).keys())
        tokens = _tokenize_name(path.stem) | _tokenize_name(doc["title"])
        for alias in doc["aliases"]:
            tokens |= _tokenize_name(alias)
        nodes[doc["path"]] = {
            **doc,
            "abs_path": path,
            "stem": path.stem,
            "identity_keys": id_keys,
            "tokens": tokens,
            "typed_neighbors": set(),
            "untyped_neighbors": set(),
            "direct_edges": {},  # target -> set of rel_types
        }

    for src_path, doc in nodes.items():
        for link in doc["links"]:
            dst = link["target"]
            if dst == src_path:
                continue
            doc["typed_neighbors"].add(("OUT:LINKS_TO", dst))
            doc["untyped_neighbors"].add(dst)
            doc["direct_edges"].setdefault(dst, set()).add("LINKS_TO")
            if dst in nodes:
                nodes[dst]["typed_neighbors"].add(("IN:LINKS_TO", src_path))
                nodes[dst]["untyped_neighbors"].add(src_path)
        for cite in doc["citations"]:
            dst = cite["resource"]
            doc["typed_neighbors"].add(("OUT:CITES", dst))
            doc["untyped_neighbors"].add(dst)
        for edge in doc["typed_edges"]:
            dst = edge["target"]
            rtype = edge["rel_type"]
            if dst == src_path:
                continue
            doc["direct_edges"].setdefault(dst, set()).add(rtype)
            if rtype in ("SAME_AS", "DIFFERENT_FROM"):
                continue
            doc["typed_neighbors"].add((f"OUT:{rtype}", dst))
            doc["untyped_neighbors"].add(dst)
            if dst in nodes:
                nodes[dst]["typed_neighbors"].add((f"IN:{rtype}", src_path))
                nodes[dst]["untyped_neighbors"].add(src_path)

    return nodes


def _augment_from_neo4j(nodes: dict[str, dict[str, Any]], client: Neo4jClient) -> None:
    rows = client.query(
        """
        MATCH (a:Document)-[r]->(b)
        WHERE type(r) <> 'HAS_SECTION'
        RETURN a.path AS src, type(r) AS rtype, b.path AS dst
        """
    )
    for node in nodes.values():
        node["typed_neighbors"] = set()
        node["untyped_neighbors"] = set()
    for row in rows:
        src, rtype, dst = row["src"], row["rtype"], row["dst"]
        if src == dst or rtype in ("SAME_AS", "DIFFERENT_FROM"):
            continue
        if src in nodes:
            nodes[src]["typed_neighbors"].add((f"OUT:{rtype}", dst))
            nodes[src]["untyped_neighbors"].add(dst)
        if dst in nodes and rtype != "CITES":
            nodes[dst]["typed_neighbors"].add((f"IN:{rtype}", src))
            nodes[dst]["untyped_neighbors"].add(src)


def _jaccard(a: set[Any], b: set[Any]) -> float:
    if not a and not b:
        return 0.0
    union = len(a | b)
    return len(a & b) / union if union else 0.0


def _hard_veto(u: dict[str, Any], v_node: dict[str, Any]) -> str | None:
    u_to_v = u["direct_edges"].get(v_node["path"], set())
    v_to_u = v_node["direct_edges"].get(u["path"], set())
    both = u_to_v | v_to_u

    if "DIFFERENT_FROM" in both:
        return "existing_different_from"
    if "MOC" in (u["type"], v_node["type"]):
        return "moc_hub_not_mergeable"
    if "SUPERSEDES" in both or "CONTRADICTS" in both:
        return "supersedes_or_contradicts_edge"
    if (
        u["type"] != v_node["type"]
        and not (u["identity_keys"] & v_node["identity_keys"])
        and _jaccard(u["tokens"], v_node["tokens"]) < 0.25
    ):
        return f"incompatible_types_{u['type']}_{v_node['type']}"
    m_u = DECISION_NUM_RE.match(u["stem"])
    m_v = DECISION_NUM_RE.match(v_node["stem"])
    if (
        u["type"] == "Decision"
        and v_node["type"] == "Decision"
        and m_u
        and m_v
        and m_u.group(1) != m_v.group(1)
        and not (u["identity_keys"] & v_node["identity_keys"])
    ):
        return "distinct_numbered_decisions"
    return None


def score_candidates(
    root: Path,
    use_neo4j: bool = False,
    min_lex_block: float = 0.15,
) -> list[dict[str, Any]]:
    nodes = _load_graph_from_markdown(root)
    if use_neo4j:
        client = Neo4jClient()
        _augment_from_neo4j(nodes, client)

    paths = sorted(nodes)
    candidates: list[dict[str, Any]] = []
    for i, pa in enumerate(paths):
        ua = nodes[pa]
        for pb in paths[i + 1 :]:
            ub = nodes[pb]
            shared_keys = sorted(ua["identity_keys"] & ub["identity_keys"])
            lex_jac = _jaccard(ua["tokens"], ub["tokens"])

            # Filter out direct links between the pair itself before computing shared neighborhood.
            ta = {item for item in ua["typed_neighbors"] if item[1] != pb}
            tb = {item for item in ub["typed_neighbors"] if item[1] != pa}
            typed_jac = _jaccard(ta, tb)

            na = ua["untyped_neighbors"] - {pb}
            nb = ub["untyped_neighbors"] - {pa}
            untyped_jac = _jaccard(na, nb)

            # Blocking step: require shared normalized key or name/alias token overlap
            # (or exceptionally high >= 0.70 typed-neighbor overlap) before scoring.
            if not shared_keys and lex_jac < min_lex_block and typed_jac < 0.70:
                continue

            veto = _hard_veto(ua, ub)
            if veto == "existing_different_from":
                continue

            lexical_sim = 1.0 if shared_keys else lex_jac
            score = round(0.65 * typed_jac + 0.15 * untyped_jac + 0.20 * lexical_sim, 4)
            if shared_keys and typed_jac >= 0.50 and score < HIGH_THRESHOLD:
                score = HIGH_THRESHOLD

            if veto is not None:
                band = "LOW_VETO"
                action = "DIFFERENT_FROM"
            elif score >= HIGH_THRESHOLD:
                band = "HIGH"
                action = "MERGE"
            elif score >= MEDIUM_THRESHOLD:
                band = "MEDIUM"
                action = "SAME_AS"
            else:
                band = "LOW"
                action = "DIFFERENT_FROM"

            candidates.append(
                {
                    "page_a": pa,
                    "page_b": pb,
                    "score": score,
                    "typed_jaccard": round(typed_jac, 4),
                    "untyped_jaccard": round(untyped_jac, 4),
                    "lexical_similarity": round(lexical_sim, 4),
                    "shared_keys": shared_keys,
                    "shared_typed_neighbors": sorted(
                        f"{rel}:{dst}" for rel, dst in (ta & tb)
                    ),
                    "veto": veto,
                    "band": band,
                    "action": action,
                }
            )

    candidates.sort(key=lambda c: (-c["score"], c["page_a"], c["page_b"]))
    return candidates


def _add_frontmatter_list_items(path: Path, key: str, items: list[str]) -> bool:
    """Insert or append string items to a YAML frontmatter list key cleanly."""
    text = path.read_text(encoding="utf-8-sig")
    yaml_text, body = v.split_frontmatter(text)
    if yaml_text is None:
        raise ValueError(f"Missing frontmatter in {path}")
    fm = v.parse_yaml(yaml_text)
    existing = fm.get(key)
    existing_items: list[str] = []
    if isinstance(existing, list):
        for entry in existing:
            if isinstance(entry, str):
                existing_items.append(entry.strip())
            elif isinstance(entry, dict) and isinstance(entry.get("target"), str):
                existing_items.append(entry["target"].strip())
    elif isinstance(existing, str) and existing.strip():
        existing_items.append(existing.strip())

    to_add = [item for item in items if item and item not in existing_items]
    if not to_add:
        return False

    yaml_lines = yaml_text.splitlines()
    key_pattern = re.compile(rf"^{re.escape(key)}:\s*(.*)$")
    key_idx = None
    for idx, line in enumerate(yaml_lines):
        if key_pattern.match(line):
            key_idx = idx
            break

    if key_idx is None:
        yaml_lines.append(f"{key}:")
        for item in to_add:
            yaml_lines.append(f"  - {item}")
    else:
        inline_match = key_pattern.match(yaml_lines[key_idx])
        inline_val = inline_match.group(1).strip() if inline_match else ""
        if inline_val.startswith("[") and inline_val.endswith("]"):
            combined = existing_items + to_add
            yaml_lines[key_idx : key_idx + 1] = [f"{key}:"] + [
                f"  - {item}" for item in combined
            ]
        else:
            insert_at = key_idx + 1
            while insert_at < len(yaml_lines) and (
                yaml_lines[insert_at].startswith("  ")
                or yaml_lines[insert_at].startswith("-")
            ):
                insert_at += 1
            for offset, item in enumerate(to_add):
                yaml_lines.insert(insert_at + offset, f"  - {item}")

    new_text = "---\n" + "\n".join(yaml_lines) + "\n---\n" + body.lstrip("\r\n")
    path.write_text(new_text, encoding="utf-8", newline="\n")
    return True


def apply_symmetric_edge(
    root: Path, page_a: str, page_b: str, field: str
) -> list[str]:
    pa, err_a = v.resolve_bundle_path(root, page_a)
    pb, err_b = v.resolve_bundle_path(root, page_b)
    if err_a or pa is None or not pa.is_file():
        raise ValueError(f"Invalid target: {page_a}")
    if err_b or pb is None or not pb.is_file():
        raise ValueError(f"Invalid target: {page_b}")

    norm_a = f"/{v.relpath(pa, root)}"
    norm_b = f"/{v.relpath(pb, root)}"
    changed: list[str] = []
    if _add_frontmatter_list_items(pa, field, [norm_b]):
        changed.append(norm_a)
    if _add_frontmatter_list_items(pb, field, [norm_a]):
        changed.append(norm_b)
    return changed


def apply_merge(
    root: Path, canonical: str, absorbed: str
) -> dict[str, Any]:
    p_can, err_c = v.resolve_bundle_path(root, canonical)
    p_abs, err_a = v.resolve_bundle_path(root, absorbed)
    if err_c or p_can is None or not p_can.is_file():
        raise ValueError(f"Invalid canonical page: {canonical}")
    if err_a or p_abs is None or not p_abs.is_file():
        raise ValueError(f"Invalid absorbed page: {absorbed}")

    norm_can = f"/{v.relpath(p_can, root)}"
    norm_abs = f"/{v.relpath(p_abs, root)}"
    if norm_can == norm_abs:
        raise ValueError("Cannot merge a page with itself")

    abs_fm = v.read_frontmatter(p_abs) or {}
    absorbed_names = []
    if isinstance(abs_fm.get("title"), str):
        absorbed_names.append(abs_fm["title"].strip())
    absorbed_names.append(p_abs.stem)
    if isinstance(abs_fm.get("aliases"), list):
        absorbed_names.extend(
            a.strip() for a in abs_fm["aliases"] if isinstance(a, str) and a.strip()
        )
    _add_frontmatter_list_items(p_can, "aliases", absorbed_names)

    rewired_files: list[str] = []
    for doc in v.iter_nodes(root):
        if doc.resolve() == p_abs.resolve():
            continue
        content = doc.read_text(encoding="utf-8-sig")
        if norm_abs in content:
            updated = content.replace(norm_abs, norm_can)
            if updated != content:
                doc.write_text(updated, encoding="utf-8", newline="\n")
                rewired_files.append(f"/{v.relpath(doc, root)}")

    archive_dir = root / "_archive"
    archive_dir.mkdir(parents=True, exist_ok=True)
    archived_path = archive_dir / p_abs.name
    shutil.move(str(p_abs), str(archived_path))

    sidecar = v.expected_claim_sidecar(root, p_abs)
    if sidecar.is_file():
        sidecar.unlink()

    return {
        "canonical": norm_can,
        "absorbed": norm_abs,
        "archived_to": f"/{v.relpath(archived_path, root)}",
        "preserved_aliases": absorbed_names,
        "rewired_files": rewired_files,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Graph-assisted three-band entity resolution for engram."
    )
    parser.add_argument("--root", type=Path, default=v.DEFAULT_ROOT)
    sub = parser.add_subparsers(dest="command")

    p_scan = sub.add_parser("scan", help="Score candidate pairs (default)")
    p_scan.add_argument("--use-neo4j", action="store_true")
    p_scan.add_argument("--json", action="store_true")

    p_same = sub.add_parser("apply-same-as", help="Record symmetric same_as frontmatter edge")
    p_same.add_argument("page_a")
    p_same.add_argument("page_b")

    p_diff = sub.add_parser("apply-different-from", help="Record symmetric different_from frontmatter edge")
    p_diff.add_argument("page_a")
    p_diff.add_argument("page_b")

    p_merge = sub.add_parser("apply-merge", help="Merge absorbed page into canonical page")
    p_merge.add_argument("canonical")
    p_merge.add_argument("absorbed")

    parser.add_argument("--use-neo4j", action="store_true")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)

    root = args.root.resolve()
    cmd = args.command or "scan"

    try:
        if cmd == "scan":
            candidates = score_candidates(root, use_neo4j=args.use_neo4j)
            if args.json:
                print(json.dumps({"count": len(candidates), "candidates": candidates}, indent=2))
            else:
                print(f"engram entity resolution: {len(candidates)} candidate pair(s)")
                for c in candidates:
                    veto_note = f" [veto={c['veto']}]" if c["veto"] else ""
                    print(
                        f"  [{c['band']} -> {c['action']}] score={c['score']} "
                        f"(typed_jaccard={c['typed_jaccard']}): {c['page_a']} <-> {c['page_b']}{veto_note}"
                    )
            return 0
        if cmd == "apply-same-as":
            changed = apply_symmetric_edge(root, args.page_a, args.page_b, "same_as")
            print(f"Recorded same_as in: {', '.join(changed) or '(already present)'}")
            return 0
        if cmd == "apply-different-from":
            changed = apply_symmetric_edge(root, args.page_a, args.page_b, "different_from")
            print(f"Recorded different_from in: {', '.join(changed) or '(already present)'}")
            return 0
        if cmd == "apply-merge":
            res = apply_merge(root, args.canonical, args.absorbed)
            print(json.dumps(res, indent=2))
            return 0
    except (ValueError, Neo4jError) as exc:
        print(f"resolve: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
