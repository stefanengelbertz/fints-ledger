"""Tests for :mod:`fints_ledger.config`."""

from __future__ import annotations

from pathlib import Path
from textwrap import dedent

import pytest

from fints_ledger.config import AppConfig, get_demo_config, load_config


def _write_config(path: Path, body: str) -> Path:
    path.write_text(dedent(body), encoding="utf-8")
    return path


def test_get_demo_config_returns_two_accounts() -> None:
    cfg = get_demo_config()
    assert isinstance(cfg, AppConfig)
    assert cfg.demo_mode is True
    assert len(cfg.accounts) == 2
    assert {a.label for a in cfg.accounts} == {"Demo checking", "Demo savings"}
    # Demo config must point at the default analyser invests DB.
    assert cfg.analyzer.invests_database.name == "invests.db"


def test_load_config_roundtrip(tmp_path: Path) -> None:
    cfg_file = _write_config(
        tmp_path / "config.yaml",
        """
        fints:
          blz: "12345678"
          endpoint: "https://bank.example/fints"
          product_id: "prod-id"
        accounts:
          - iban: "DE89370400440532013000"
            label: "Checking"
        archive:
          database: "custom/tx.db"
          csv_export: "custom/tx.csv"
        retry:
          max_attempts: 5
          delay_minutes: 2
        logging:
          level: "DEBUG"
        """,
    )

    cfg = load_config(cfg_file)

    assert cfg.fints.blz == "12345678"
    assert cfg.fints.endpoint == "https://bank.example/fints"
    assert cfg.accounts[0].iban == "DE89370400440532013000"
    assert cfg.accounts[0].label == "Checking"
    assert cfg.archive.database.name == "tx.db"
    assert cfg.archive.csv_export.name == "tx.csv"
    assert cfg.retry.max_attempts == 5
    assert cfg.retry.delay_minutes == 2
    assert cfg.logging.level == "DEBUG"


def test_load_config_rejects_missing_fints_fields(tmp_path: Path) -> None:
    cfg_file = _write_config(
        tmp_path / "config.yaml",
        """
        fints:
          blz: "12345678"
          endpoint: "https://bank.example/fints"
        accounts:
          - iban: "DE89370400440532013000"
        """,
    )
    with pytest.raises(ValueError, match="product_id"):
        load_config(cfg_file)


def test_load_config_rejects_empty_accounts(tmp_path: Path) -> None:
    cfg_file = _write_config(
        tmp_path / "config.yaml",
        """
        fints:
          blz: "12345678"
          endpoint: "https://bank.example/fints"
          product_id: "prod-id"
        accounts: []
        """,
    )
    with pytest.raises(ValueError, match="account"):
        load_config(cfg_file)


def test_load_config_rejects_non_mapping(tmp_path: Path) -> None:
    cfg_file = tmp_path / "config.yaml"
    cfg_file.write_text("- not\n- a\n- mapping\n", encoding="utf-8")
    with pytest.raises(ValueError, match="mapping"):
        load_config(cfg_file)
