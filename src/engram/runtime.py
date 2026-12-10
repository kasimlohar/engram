"""Cross-platform runtime helpers and external-service setup hints for engram."""

from __future__ import annotations

from importlib import resources
from pathlib import Path
import shutil
import subprocess
import sys


def default_root() -> Path:
    """Return the current working directory as the default vault root."""
    return Path(".")


def find_templates_dir() -> Path:
    """Locate the bundled templates/ directory from wheel resources or repo checkout."""
    try:
        pkg_tpl = resources.files("engram").joinpath("templates")
        candidate = Path(str(pkg_tpl))
        if candidate.is_dir():
            return candidate
    except Exception:
        pass
    repo_tpl = Path(__file__).resolve().parents[2] / "templates"
    if repo_tpl.is_dir():
        return repo_tpl
    raise FileNotFoundError(
        "Unable to locate engram templates directory. Reinstall the package or run from a source checkout."
    )


def find_integrations_dir() -> Path:
    """Locate the bundled integrations/ directory from wheel resources or repo checkout."""
    try:
        pkg_int = resources.files("engram").joinpath("integrations")
        candidate = Path(str(pkg_int))
        if candidate.is_dir():
            return candidate
    except Exception:
        pass
    repo_int = Path(__file__).resolve().parents[2] / "integrations"
    if repo_int.is_dir():
        return repo_int
    raise FileNotFoundError(
        "Unable to locate engram integrations directory. Reinstall the package or run from a source checkout."
    )


def find_git_toplevel(path: Path) -> Path | None:
    """Return the Git repository toplevel containing path, or None if not in a repo."""
    try:
        proc = subprocess.run(
            ["git", "-C", str(path), "rev-parse", "--show-toplevel"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        if proc.returncode == 0 and proc.stdout.strip():
            return Path(proc.stdout.strip()).resolve()
    except OSError:
        pass
    return None


def check_qmd() -> str | None:
    """Return path to the `qmd` executable if installed on PATH, else None."""
    return shutil.which("qmd")


def qmd_setup_hint() -> str:
    return (
        "Hint: `qmd` is not installed on PATH. Install Node.js >= 22 and run:\n"
        "  npm install -g @tobilu/qmd\n"
        "Or skip hybrid indexing with QMD_SKIP_REINDEX=1 (or --skip-qmd)."
    )


def neo4j_setup_hint(detail: str | None = None) -> str:
    prefix = f"Neo4j unavailable ({detail}).\n" if detail else "Neo4j unavailable.\n"
    return (
        f"{prefix}"
        "Hint: Start a local Neo4j container from your vault root:\n"
        "  docker compose up -d\n"
        "And verify NEO4J_HTTP_URL (default http://127.0.0.1:7474) and "
        "NEO4J_AUTH (default neo4j/engram-local), or pass NEO4J_SKIP_SYNC=1 / --skip-neo4j."
    )


def print_hint(message: str) -> None:
    print(message, file=sys.stderr)
