"""Shared pytest fixtures for the FinTS Ledger test suite."""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

# Make the project root importable even without ``pip install -e .`` — handy
# for first-time contributors and CI setups that run ``pytest`` directly.
_PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))


@pytest.fixture
def master_key(monkeypatch: pytest.MonkeyPatch) -> str:
    """Set BANKING_MASTER_KEY to a known value for the duration of a test."""
    key = "unit-test-master-key"
    monkeypatch.setenv("BANKING_MASTER_KEY", key)
    return key


@pytest.fixture
def isolated_home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Point FINTS_LEDGER_HOME at an isolated, empty directory for the test."""
    monkeypatch.setenv("FINTS_LEDGER_HOME", str(tmp_path))
    monkeypatch.chdir(tmp_path)
    return tmp_path


@pytest.fixture(autouse=True)
def _clear_master_key_by_default(monkeypatch: pytest.MonkeyPatch) -> None:
    """Ensure no stray BANKING_MASTER_KEY leaks between tests unless fixture re-sets it."""
    if "BANKING_MASTER_KEY" in os.environ:
        monkeypatch.delenv("BANKING_MASTER_KEY", raising=False)
