"""Tests for :func:`fints_ledger.config.apply_section`."""

from __future__ import annotations

from pathlib import Path
from textwrap import dedent

import pytest

from fints_ledger.config import (
    AccountConfig,
    AppConfig,
    SyncConfig,
    apply_section,
    load_config,
)


@pytest.fixture
def base_cfg(tmp_path: Path) -> AppConfig:
    cfg_file = tmp_path / "config.yaml"
    cfg_file.write_text(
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
    return load_config(cfg_file)


def test_apply_section_updates_fints_from_dict(base_cfg: AppConfig) -> None:
    new_cfg = apply_section(base_cfg, fints={"endpoint": "https://other.example/fints"})
    assert new_cfg.fints.endpoint == "https://other.example/fints"
    # untouched fields are preserved
    assert new_cfg.fints.blz == base_cfg.fints.blz
    assert new_cfg.fints.product_id == base_cfg.fints.product_id


def test_apply_section_updates_sync_from_dataclass(base_cfg: AppConfig) -> None:
    new_sync = SyncConfig(
        enabled=True,
        interval_minutes=120,
        jitter_seconds=10,
        run_on_startup=True,
        retry_in_schedule=False,
    )
    new_cfg = apply_section(base_cfg, sync=new_sync)
    assert new_cfg.sync.enabled is True
    assert new_cfg.sync.interval_minutes == 120
    assert new_cfg.sync.run_on_startup is True
    assert new_cfg.sync.retry_in_schedule is False


def test_apply_section_replaces_accounts_with_dict_list(base_cfg: AppConfig) -> None:
    new_cfg = apply_section(
        base_cfg,
        accounts=[
            {"iban": "DE89370400440532013000", "label": "A"},
            {"iban": "DE44500105176123456789", "label": "B"},
        ],
    )
    assert [a.iban for a in new_cfg.accounts] == [
        "DE89370400440532013000",
        "DE44500105176123456789",
    ]


def test_apply_section_replaces_accounts_with_dataclass_list(base_cfg: AppConfig) -> None:
    new_cfg = apply_section(
        base_cfg,
        accounts=[AccountConfig(iban="DE44500105176123456789", label="Savings")],
    )
    assert len(new_cfg.accounts) == 1
    assert new_cfg.accounts[0].label == "Savings"


def test_apply_section_notification_parses_string_list(base_cfg: AppConfig) -> None:
    new_cfg = apply_section(
        base_cfg,
        notification={
            "enabled": "true",
            "smtp_host": "smtp.example.com",
            "smtp_port": "587",
            "from_address": "bot@example.com",
            "to_addresses": "alice@example.com\nbob@example.com, carol@example.com",
        },
    )
    assert new_cfg.notification.enabled is True
    assert new_cfg.notification.smtp_port == 587
    assert new_cfg.notification.to_addresses == [
        "alice@example.com",
        "bob@example.com",
        "carol@example.com",
    ]


def test_apply_section_archive_resolves_relative_paths(base_cfg: AppConfig) -> None:
    new_cfg = apply_section(
        base_cfg,
        archive={"database": "var/data/custom.db", "csv_export": "var/data/custom.csv"},
    )
    assert new_cfg.archive.database.name == "custom.db"
    assert new_cfg.archive.csv_export.name == "custom.csv"


def test_apply_section_rejects_unknown_section(base_cfg: AppConfig) -> None:
    with pytest.raises(ValueError, match="Unknown configuration section"):
        apply_section(base_cfg, banana={"x": 1})


def test_apply_section_rejects_unknown_field(base_cfg: AppConfig) -> None:
    with pytest.raises(ValueError, match="Unknown field"):
        apply_section(base_cfg, sync={"frobnicate": True})


def test_apply_section_rejects_empty_accounts(base_cfg: AppConfig) -> None:
    with pytest.raises(ValueError, match="account"):
        apply_section(base_cfg, accounts=[])


def test_apply_section_rejects_account_without_iban(base_cfg: AppConfig) -> None:
    with pytest.raises(ValueError, match="iban"):
        apply_section(base_cfg, accounts=[{"iban": "", "label": "x"}])


def test_apply_section_rejects_more_than_one_kwarg(base_cfg: AppConfig) -> None:
    with pytest.raises(ValueError, match="one section"):
        apply_section(base_cfg, sync={}, retry={})


def test_apply_section_does_not_mutate_input(base_cfg: AppConfig) -> None:
    old_blz = base_cfg.fints.blz
    apply_section(base_cfg, fints={"blz": "99999999"})
    assert base_cfg.fints.blz == old_blz
