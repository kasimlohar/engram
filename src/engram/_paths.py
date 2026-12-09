"""Path discovery, tier configuration, and template resolution for engram."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


CONFIG_FILENAME = ".engram.json"

TIER_AGENTS_LIMITS: dict[int, int] = {
    1: 60,
    2: 80,
    3: 100,
    4: 120,
    5: 150,
}


def resolve_vault_root(path_arg: Path | str | None = None) -> Path:
    """Resolve explicit vault path or walk upward from cwd for an engram bundle."""
    if path_arg is not None:
        return Path(path_arg).expanduser().resolve()

    cwd = Path.cwd().resolve()
    for candidate in (cwd, *cwd.parents):
        if (candidate / CONFIG_FILENAME).is_file():
            return candidate
        if (candidate / "AGENTS.md").is_file() and (
            (candidate / "_sources").is_dir() or (candidate / "wiki").is_dir()
        ):
            return candidate
    return cwd


def read_vault_config(root: Path) -> dict[str, Any]:
    """Read optional .engram.json metadata from a vault root."""
    cfg_path = root / CONFIG_FILENAME
    if not cfg_path.is_file():
        return {}
    try:
        data = json.loads(cfg_path.read_text(encoding="utf-8-sig"))
    except (OSError, json.JSONDecodeError):
        return {}
    return data if isinstance(data, dict) else {}


def write_vault_config(root: Path, tier: int, extra: dict[str, Any] | None = None) -> Path:
    """Write .engram.json tier configuration inside a vault root."""
    if tier < 1 or tier > 5:
        raise ValueError(f"tier must be between 1 and 5; got {tier}")
    cfg = read_vault_config(root)
    cfg["tier"] = tier
    if extra:
        cfg.update(extra)
    cfg_path = root / CONFIG_FILENAME
    cfg_path.write_text(json.dumps(cfg, indent=2) + "\n", encoding="utf-8", newline="\n")
    return cfg_path


def detect_vault_tier(root: Path, override_tier: int | None = None) -> int:
    """Detect vault tier from override, .engram.json, or directory layout."""
    if override_tier is not None:
        if override_tier < 1 or override_tier > 5:
            raise ValueError(f"tier must be between 1 and 5; got {override_tier}")
        return override_tier

    cfg = read_vault_config(root)
    cfg_tier = cfg.get("tier")
    if isinstance(cfg_tier, int) and 1 <= cfg_tier <= 5:
        return cfg_tier

    if (root / "_errors").is_dir() or (root / "_attestations").is_dir():
        return 5
    if (root / "schema" / "engram.yaml").is_file() or (root / "_quarantine").is_dir():
        return 4
    if (root / ".claims").is_dir() or (root / "docker-compose.yml").is_file():
        return 3
    if (root / "wiki" / "mocs").is_dir():
        return 2
    return 1


def templates_dir() -> Path:
    """Locate packaged templates directory (wheel) or repo templates/ directory."""
    packaged = Path(__file__).resolve().parent / "templates"
    if packaged.is_dir():
        return packaged
    repo_templates = Path(__file__).resolve().parents[2] / "templates"
    if repo_templates.is_dir():
        return repo_templates
    raise FileNotFoundError(
        "engram templates directory not found (neither packaged engram/templates nor repo templates/)"
    )
