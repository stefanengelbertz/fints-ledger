"""Smoke tests for the pure save actions used by Settings callbacks."""

from __future__ import annotations

from pathlib import Path
from textwrap import dedent

import pytest

from fints_ledger.analyzer.settings_actions import (
    save_accounts,
    save_analyzer,
    save_archive,
    save_credential_file,
    save_fints,
    save_logging,
    save_notification,
    save_retry,
    save_sync,
)
from fints_ledger.app_state import AppState
from fints_ledger.config import load_config


def _write_min_config(path: Path) -> None:
    path.write_text(
        dedent(
            """
            fints:
              blz: "12345678"
              endpoint: "https://bank.example/fints"
              product_id: "prod-id"
            accounts:
              - iban: "DE89370400440532013000"
                label: "Checking"
            """
        ),
        encoding="utf-8",
    )


@pytest.fixture
def state(tmp_path: Path) -> AppState:
    cfg_file = tmp_path / "config.yaml"
    _write_min_config(cfg_file)
    cfg = load_config(cfg_file)
    return AppState(cfg_file, cfg)


def _yaml(state: AppState) -> str:
    return state.config_path.read_text(encoding="utf-8")


def test_save_fints_persists_to_disk(state: AppState) -> None:
    res = save_fints(state, endpoint="https://other/fints", product_id="X")
    assert res.ok, res.feedback
    assert state.cfg.fints.endpoint == "https://other/fints"
    assert state.cfg.fints.product_id == "X"
    assert "https://other/fints" in _yaml(state)


def test_save_fints_preserves_blz(state: AppState) -> None:
    original_blz = state.cfg.fints.blz
    res = save_fints(state, endpoint="https://changed/fints", product_id="Y")
    assert res.ok, res.feedback
    assert state.cfg.fints.blz == original_blz


def test_save_accounts_persists_two_rows(state: AppState) -> None:
    res = save_accounts(
        state,
        rows=[
            {"iban": "DE89370400440532013000", "label": "A"},
            {"iban": "DE44500105176123456789", "label": "B"},
        ],
    )
    assert res.ok, res.feedback
    assert [a.iban for a in state.cfg.accounts] == [
        "DE89370400440532013000",
        "DE44500105176123456789",
    ]


def test_save_accounts_rejects_empty(state: AppState) -> None:
    res = save_accounts(state, rows=[{"iban": "", "label": "nope"}])
    assert not res.ok
    assert "IBAN" in res.feedback


def test_save_sync_calls_reschedule(state: AppState) -> None:
    class _StubScheduler:
        def __init__(self) -> None:
            self.calls = 0

        def reschedule(self) -> None:
            self.calls += 1

    sched = _StubScheduler()
    state.set_scheduler(sched)

    res = save_sync(
        state,
        sync={
            "enabled": True,
            "interval_minutes": 90,
            "jitter_seconds": 5,
            "run_on_startup": False,
            "retry_in_schedule": True,
        },
    )
    assert res.ok, res.feedback
    assert state.cfg.sync.interval_minutes == 90
    assert sched.calls == 1


def test_save_sync_tolerates_missing_scheduler(state: AppState) -> None:
    res = save_sync(
        state,
        sync={
            "enabled": False,
            "interval_minutes": 60,
            "jitter_seconds": 0,
            "run_on_startup": False,
            "retry_in_schedule": True,
        },
    )
    assert res.ok, res.feedback
    assert state.scheduler is None


def test_save_sync_rejects_negative_interval(state: AppState) -> None:
    res = save_sync(
        state,
        sync={
            "enabled": True,
            "interval_minutes": -1,
            "jitter_seconds": 0,
            "run_on_startup": False,
            "retry_in_schedule": False,
        },
    )
    assert not res.ok


def test_save_notification_parses_recipients(state: AppState) -> None:
    res = save_notification(
        state,
        notification={
            "enabled": True,
            "smtp_host": "smtp.example.com",
            "smtp_port": 587,
            "smtp_use_tls": True,
            "smtp_username": "u",
            "from_address": "f@example.com",
            "to_addresses": "alice@example.com\nbob@example.com",
            "subject_prefix": "[X]",
        },
    )
    assert res.ok, res.feedback
    assert state.cfg.notification.to_addresses == [
        "alice@example.com",
        "bob@example.com",
    ]


def test_save_archive_updates_paths(state: AppState) -> None:
    res = save_archive(
        state,
        archive={"database": "var/data/x.db", "csv_export": "var/data/x.csv"},
    )
    assert res.ok, res.feedback
    assert state.cfg.archive.database.name == "x.db"
    assert state.cfg.archive.csv_export.name == "x.csv"


def test_save_analyzer_rejects_invalid_port(state: AppState) -> None:
    res = save_analyzer(state, analyzer={"host": "0.0.0.0", "port": 0, "invests_database": "var/data/i.db"})
    assert not res.ok
    assert "port" in res.feedback.lower()


def test_save_logging_updates_level(state: AppState) -> None:
    res = save_logging(
        state,
        logging_section={
            "level": "DEBUG",
            "file": "var/logs/app.log",
            "max_bytes": 1024,
            "backup_count": 3,
        },
    )
    assert res.ok, res.feedback
    assert state.cfg.logging.level == "DEBUG"
    assert state.cfg.logging.backup_count == 3


def test_save_logging_rejects_invalid_level(state: AppState) -> None:
    res = save_logging(
        state,
        logging_section={
            "level": "BOGUS",
            "file": "var/logs/app.log",
            "max_bytes": 1024,
            "backup_count": 0,
        },
    )
    assert not res.ok


def test_save_retry_persists(state: AppState) -> None:
    res = save_retry(state, retry={"max_attempts": 7, "delay_minutes": 0})
    assert res.ok, res.feedback
    assert state.cfg.retry.max_attempts == 7


def test_save_credential_file_updates_path(state: AppState, tmp_path: Path) -> None:
    target = tmp_path / "other-creds.enc"
    res = save_credential_file(state, path=str(target))
    assert res.ok, res.feedback
    assert state.cfg.credential_file == target.resolve()
