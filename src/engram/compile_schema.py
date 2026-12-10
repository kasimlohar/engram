"""Compile schema/engram.yaml (LinkML) into JSON Schema and SHACL shapes."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from typing import Any

from . import validate as v


def _enum_values(model: dict[str, Any], name: str) -> list[str]:
    enums = model.get("enums") or {}
    enum_def = enums.get(name) or {}
    pvs = enum_def.get("permissible_values") or {}
    return list(pvs.keys())


def build_json_schema(model: dict[str, Any]) -> dict[str, Any]:
    node_types = _enum_values(model, "CanonicalNodeType")
    statuses = _enum_values(model, "NodeStatus")
    trust_tiers = _enum_values(model, "TrustTier")
    iso_pattern = r"^\d{4}-\d{2}-\d{2}(?:[T ]\d{2}:\d{2}(?::\d{2})?(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})?)?$"

    edge_list_schema = {
        "type": "array",
        "items": {"$ref": "#/$defs/TypedEdgeTarget"},
    }

    return {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "$id": f"{model.get('id', 'https://w3id.org/engram/schema')}.json",
        "title": model.get("title", "engram OKF v0.2 Schema"),
        "description": "Compiled deterministically from schema/engram.yaml (LinkML).",
        "type": "object",
        "additionalProperties": False,
        "required": [
            "type",
            "title",
            "status",
            "generated",
            "stale_after",
            "sources",
            "trust_tier",
            "tenant",
            "acl",
        ],
        "properties": {
            "type": {"type": "string", "enum": node_types},
            "title": {"type": "string", "minLength": 1},
            "status": {"type": "string", "enum": statuses},
            "generated": {"$ref": "#/$defs/GeneratedMeta"},
            "verified": {
                "type": "array",
                "items": {"$ref": "#/$defs/VerifiedEntry"},
            },
            "stale_after": {"type": "string", "pattern": iso_pattern},
            "valid_from": {"type": ["string", "null"], "pattern": iso_pattern},
            "valid_to": {"type": ["string", "null"], "pattern": iso_pattern},
            "trust_tier": {"type": "string", "enum": trust_tiers},
            "tenant": {"type": "string", "pattern": r"^[a-z0-9][a-z0-9_-]{0,62}$"},
            "acl": {
                "type": "array",
                "minItems": 1,
                "items": {"type": "string", "minLength": 1},
            },
            "aliases": {
                "type": "array",
                "items": {"type": "string", "minLength": 1},
            },
            "sources": {
                "type": "array",
                "items": {"$ref": "#/$defs/SourceRef"},
            },
            "depends_on": edge_list_schema,
            "supersedes": edge_list_schema,
            "contradicts": edge_list_schema,
            "related": edge_list_schema,
            "same_as": edge_list_schema,
            "different_from": edge_list_schema,
        },
        "$defs": {
            "GeneratedMeta": {
                "type": "object",
                "additionalProperties": False,
                "required": ["by", "at"],
                "properties": {
                    "by": {"type": "string", "minLength": 1},
                    "at": {"type": "string", "pattern": iso_pattern},
                },
            },
            "VerifiedEntry": {
                "type": "object",
                "additionalProperties": False,
                "required": ["by", "at"],
                "properties": {
                    "by": {"type": "string", "pattern": r"^(?:human|process):\S+$"},
                    "at": {"type": "string", "pattern": iso_pattern},
                },
            },
            "SourceRef": {
                "type": "object",
                "additionalProperties": False,
                "required": ["id", "resource", "sha256"],
                "properties": {
                    "id": {"type": "string", "minLength": 1},
                    "resource": {"type": "string", "pattern": r"^/_sources/.+$"},
                    "sha256": {"type": "string", "pattern": r"^[0-9a-fA-F]{64}$"},
                },
            },
            "TypedEdgeTarget": {
                "oneOf": [
                    {"type": "string", "pattern": r"^/.+$"},
                    {
                        "type": "object",
                        "additionalProperties": False,
                        "required": ["target"],
                        "properties": {
                            "target": {"type": "string", "pattern": r"^/.+$"},
                            "valid_from": {"type": ["string", "null"], "pattern": iso_pattern},
                            "valid_to": {"type": ["string", "null"], "pattern": iso_pattern},
                        },
                    },
                ]
            },
        },
    }


def build_shacl(model: dict[str, Any]) -> str:
    node_types = " ".join(f'"{t}"' for t in _enum_values(model, "CanonicalNodeType"))
    statuses = " ".join(f'"{s}"' for s in _enum_values(model, "NodeStatus"))
    trust_tiers = " ".join(f'"{t}"' for t in _enum_values(model, "TrustTier"))
    return f"""@prefix sh: <http://www.w3.org/ns/shacl#> .
@prefix xsd: <http://www.w3.org/2001/XMLSchema#> .
@prefix engram: <https://w3id.org/engram/schema/> .

# Compiled deterministically from schema/engram.yaml (LinkML).
engram:BaseNodeShape
    a sh:NodeShape ;
    sh:targetClass engram:BaseNode ;
    sh:property [
        sh:path engram:type ;
        sh:minCount 1 ;
        sh:maxCount 1 ;
        sh:in ( {node_types} ) ;
    ] ;
    sh:property [
        sh:path engram:title ;
        sh:minCount 1 ;
        sh:maxCount 1 ;
        sh:datatype xsd:string ;
    ] ;
    sh:property [
        sh:path engram:status ;
        sh:minCount 1 ;
        sh:maxCount 1 ;
        sh:in ( {statuses} ) ;
    ] ;
    sh:property [
        sh:path engram:trust_tier ;
        sh:minCount 1 ;
        sh:maxCount 1 ;
        sh:in ( {trust_tiers} ) ;
    ] ;
    sh:property [
        sh:path engram:tenant ;
        sh:minCount 1 ;
        sh:maxCount 1 ;
        sh:pattern "^[a-z0-9][a-z0-9_-]{{0,62}}$" ;
    ] ;
    sh:property [
        sh:path engram:acl ;
        sh:minCount 1 ;
        sh:datatype xsd:string ;
    ] ;
    sh:property [
        sh:path engram:stale_after ;
        sh:minCount 1 ;
        sh:maxCount 1 ;
    ] .
"""


def add_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--root", type=Path, default=v.DEFAULT_ROOT, help="Vault root directory")
    parser.add_argument("--linkml", type=Path, default=None)
    parser.add_argument("--json-schema", type=Path, default=None)
    parser.add_argument("--shacl", type=Path, default=None)
    parser.add_argument(
        "--check",
        action="store_true",
        help="Verify generated artifacts match schema/engram.yaml without writing",
    )


def run(args: argparse.Namespace) -> int:
    root = args.root.resolve()
    linkml_path = (args.linkml or (root / "schema" / "engram.yaml")).resolve()
    json_schema_path = (args.json_schema or (root / "schema" / "engram.schema.json")).resolve()
    shacl_path = (args.shacl or (root / "schema" / "engram.shacl.ttl")).resolve()

    if not linkml_path.is_file():
        print(f"compile_schema: LinkML file not found: {linkml_path}", file=sys.stderr)
        return 2

    model = v.parse_yaml(linkml_path.read_text(encoding="utf-8-sig"))
    schema_text = json.dumps(build_json_schema(model), indent=2) + "\n"
    shacl_text = build_shacl(model)

    if args.check:
        mismatches = []
        if not json_schema_path.is_file() or json_schema_path.read_text(encoding="utf-8") != schema_text:
            mismatches.append(str(json_schema_path))
        if not shacl_path.is_file() or shacl_path.read_text(encoding="utf-8") != shacl_text:
            mismatches.append(str(shacl_path))
        if mismatches:
            print("compile_schema: out of sync with engram.yaml: " + ", ".join(mismatches), file=sys.stderr)
            return 1
        print("compile_schema: PASS (engram.schema.json and engram.shacl.ttl match engram.yaml)")
        return 0

    json_schema_path.parent.mkdir(parents=True, exist_ok=True)
    json_schema_path.write_text(schema_text, encoding="utf-8", newline="\n")
    shacl_path.write_text(shacl_text, encoding="utf-8", newline="\n")
    print(f"compile_schema: wrote {json_schema_path.name} and {shacl_path.name}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Compile engram LinkML schema into JSON Schema and SHACL."
    )
    add_arguments(parser)
    return run(parser.parse_args(argv))


if __name__ == "__main__":
    raise SystemExit(main())
