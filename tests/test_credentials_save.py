"""Round-trip tests for the credential save paths.

Two distinct save flows exist:

- :func:`save_credentials` updates banking username + PIN (Bank-connection tab).
- :func:`save_smtp_password` updates only the SMTP password (Notifications tab).
"""

from __future__ import annotations

from pathlib import Path
from textwrap import dedent

import pytest

from fints_ledger.analyzer.settings_actions import save_credentials, save_smtp_password
from fints_ledger.app_state import AppState
from fints_ledger.config import load_config
from fints_ledger.credential_store import load_credentials, store_credentials


def _write_config(cfg_path: Path, cred_path: Path) -> None:
    cfg_path.write_text(
        dedent(
            f"""
            fints:
              blz: "12345678"
              endpoint: "https://bank.example/fints"
              product_id: "prod-id"
            accounts:
              - iban: "DE89370400440532013000"
                label: "Checking"
            credential_file: "{cred_path.as_posix()}"
            """
        ),
        encoding="utf-8",
    )


@pytest.fixture
def state(tmp_path: Path) -> AppState:
    cfg_file = tmp_path / "config.yaml"
    cred_file = tmp_path / "credentials.enc"
    _write_config(cfg_file, cred_file)
    cfg = load_config(cfg_file)
    return AppState(cfg_file, cfg)


# ---------------------------------------------------------------------------
# save_credentials (banking username + PIN)
# ---------------------------------------------------------------------------


def test_save_credentials_requires_unlock(state: AppState) -> None:
    assert not state.is_unlocked()
    res = save_credentials(state, username="alice", pin="0000")
    assert not res.ok
    assert "Unlock" in res.feedback


def test_save_credentials_initial_write(state: AppState) -> None:
    state.set_master_key("test-master")
    res = save_credentials(state, username="alice", pin="0000", replace_all=True)
    assert res.ok, res.feedback
    creds = load_credentials(state.cfg.credential_file, master_key="test-master")
    assert creds == {"username": "alice", "pin": "0000", "smtp_password": ""}


def test_save_credentials_partial_update_keeps_other_fields(state: AppState) -> None:
    state.set_master_key("test-master")
    store_credentials(
        state.cfg.credential_file,
        "alice",
        "0000",
        smtp_password="initial-smtp",
        master_key="test-master",
    )

    res = save_credentials(state, username="", pin="9999")
    assert res.ok, res.feedback
    creds = load_credentials(state.cfg.credential_file, master_key="test-master")
    assert creds["username"] == "alice"
    assert creds["pin"] == "9999"
    assert creds["smtp_password"] == "initial-smtp"


def test_save_credentials_does_not_touch_smtp_password(state: AppState) -> None:
    state.set_master_key("test-master")
    store_credentials(
        state.cfg.credential_file,
        "alice",
        "0000",
        smtp_password="keep-me",
        master_key="test-master",
    )

    res = save_credentials(state, username="bob", pin="1234", replace_all=True)
    assert res.ok, res.feedback
    creds = load_credentials(state.cfg.credential_file, master_key="test-master")
    assert creds["smtp_password"] == "keep-me"


def test_save_credentials_rejects_empty_username(state: AppState) -> None:
    state.set_master_key("test-master")
    res = save_credentials(state, username="", pin="", replace_all=True)
    assert not res.ok
    assert "username" in res.feedback.lower()


def test_save_credentials_wrong_master_key_for_existing_blob(state: AppState) -> None:
    store_credentials(
        state.cfg.credential_file,
        "alice",
        "0000",
        smtp_password="x",
        master_key="original-key",
    )
    state.set_master_key("DIFFERENT-key")
    res = save_credentials(state, username="", pin="rotated")
    assert not res.ok
    assert "credentials" in res.feedback.lower() or "decryption" in res.feedback.lower()


# ---------------------------------------------------------------------------
# save_smtp_password (SMTP password only)
# ---------------------------------------------------------------------------


def test_save_smtp_password_requires_unlock(state: AppState) -> None:
    res = save_smtp_password(state, smtp_password="x")
    assert not res.ok
    assert "Unlock" in res.feedback


def test_save_smtp_password_requires_existing_banking_credentials(state: AppState) -> None:
    state.set_master_key("test-master")
    res = save_smtp_password(state, smtp_password="x")
    assert not res.ok
    assert "username" in res.feedback.lower() or "pin" in res.feedback.lower()


def test_save_smtp_password_updates_only_smtp(state: AppState) -> None:
    state.set_master_key("test-master")
    store_credentials(
        state.cfg.credential_file,
        "alice",
        "0000",
        smtp_password="old",
        master_key="test-master",
    )
    res = save_smtp_password(state, smtp_password="hunter2")
    assert res.ok, res.feedback
    creds = load_credentials(state.cfg.credential_file, master_key="test-master")
    assert creds == {"username": "alice", "pin": "0000", "smtp_password": "hunter2"}


def test_save_smtp_password_empty_requires_replace_flag(state: AppState) -> None:
    state.set_master_key("test-master")
    store_credentials(
        state.cfg.credential_file,
        "alice",
        "0000",
        smtp_password="keep-me",
        master_key="test-master",
    )
    res = save_smtp_password(state, smtp_password="")
    assert not res.ok
    creds = load_credentials(state.cfg.credential_file, master_key="test-master")
    assert creds["smtp_password"] == "keep-me"


def test_save_smtp_password_clears_with_replace_flag(state: AppState) -> None:
    state.set_master_key("test-master")
    store_credentials(
        state.cfg.credential_file,
        "alice",
        "0000",
        smtp_password="old",
        master_key="test-master",
    )
    res = save_smtp_password(state, smtp_password="", replace=True)
    assert res.ok, res.feedback
    creds = load_credentials(state.cfg.credential_file, master_key="test-master")
    assert creds["smtp_password"] == ""
