"""Tests for :mod:`fints_ledger.credential_store`."""

from __future__ import annotations

from pathlib import Path

import pytest
from cryptography.fernet import InvalidToken

from fints_ledger.credential_store import load_credentials, store_credentials


def test_store_and_load_roundtrip(tmp_path: Path, master_key: str) -> None:
    creds_path = tmp_path / "credentials.enc"
    store_credentials(creds_path, "alice", "secret-pin")

    loaded = load_credentials(creds_path)
    assert loaded == {"username": "alice", "pin": "secret-pin", "smtp_password": ""}


def test_load_raises_with_wrong_master_key(
    tmp_path: Path,
    master_key: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    creds_path = tmp_path / "credentials.enc"
    store_credentials(creds_path, "alice", "secret-pin")

    monkeypatch.setenv("BANKING_MASTER_KEY", "WRONG-KEY")
    with pytest.raises(InvalidToken):
        load_credentials(creds_path)


def test_load_raises_when_file_missing(tmp_path: Path, master_key: str) -> None:
    missing = tmp_path / "does-not-exist.enc"
    with pytest.raises(FileNotFoundError):
        load_credentials(missing)


def test_explicit_master_key_overrides_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    creds_path = tmp_path / "credentials.enc"
    store_credentials(creds_path, "bob", "pin-2", master_key="explicit-key")

    # BANKING_MASTER_KEY deliberately unset; rely on explicit key for load too.
    monkeypatch.delenv("BANKING_MASTER_KEY", raising=False)
    loaded = load_credentials(creds_path, master_key="explicit-key")
    assert loaded == {"username": "bob", "pin": "pin-2", "smtp_password": ""}


def test_missing_env_var_raises_when_no_explicit_key(tmp_path: Path) -> None:
    creds_path = tmp_path / "credentials.enc"
    with pytest.raises(EnvironmentError, match="BANKING_MASTER_KEY"):
        store_credentials(creds_path, "x", "y")
