"""Shared pytest fixtures for engram tests."""

from __future__ import annotations

from pathlib import Path
import shutil

import pytest

from engram.init_vault import init_vault

REPO_ROOT = Path(__file__).resolve().parents[1]
DEMO_VAULT = REPO_ROOT / "examples" / "demo-vault"


@pytest.fixture()
def demo_vault_root() -> Path:
    assert DEMO_VAULT.is_dir()
    return DEMO_VAULT


@pytest.fixture()
def vault_copy(tmp_path: Path) -> Path:
    dest = tmp_path / "vault"
    shutil.copytree(DEMO_VAULT, dest)
    return dest


@pytest.fixture()
def fresh_vault(tmp_path: Path) -> Path:
    dest = tmp_path / "fresh-vault"
    init_vault(dest)
    return dest
