"""Shared pytest fixtures for engram Tier 1-5 tests."""

from __future__ import annotations

from pathlib import Path
import subprocess
import pytest

from engram import scaffold

REPO_ROOT = Path(__file__).resolve().parent.parent
DEMO_VAULT = REPO_ROOT / "examples" / "demo-vault"


@pytest.fixture
def tier1_vault(tmp_path: Path) -> Path:
    vault = tmp_path / "vault-t1"
    scaffold.init_vault(vault, tier=1)
    return vault


@pytest.fixture
def tier4_vault(tmp_path: Path) -> Path:
    vault = tmp_path / "vault-t4"
    scaffold.init_vault(vault, tier=4)
    return vault


@pytest.fixture
def tier5_vault(tmp_path: Path) -> Path:
    vault = tmp_path / "vault-t5"
    scaffold.init_vault(vault, tier=5)
    return vault


def init_git_repo(repo_dir: Path) -> None:
    subprocess.run(["git", "-C", str(repo_dir), "init", "-b", "main"], check=True, capture_output=True)
    subprocess.run(["git", "-C", str(repo_dir), "config", "user.name", "Engram CI"], check=True, capture_output=True)
    subprocess.run(["git", "-C", str(repo_dir), "config", "user.email", "ci@example.org"], check=True, capture_output=True)
    subprocess.run(["git", "-C", str(repo_dir), "add", "-A"], check=True, capture_output=True)
    subprocess.run(["git", "-C", str(repo_dir), "commit", "-m", "initial commit"], check=True, capture_output=True)
