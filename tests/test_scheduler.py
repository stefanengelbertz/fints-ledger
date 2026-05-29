"""Tests for :mod:`fints_ledger.scheduler`."""

from __future__ import annotations

from pathlib import Path
from textwrap import dedent

from fints_ledger.app_state import AppState
from fints_ledger.config import load_config
from fints_ledger.scheduler import FetchScheduler


def _write_minimal_config(path: Path) -> None:
    path.write_text(
        dedent(
            """
            fints:
              blz: "12345678"
              endpoint: "https://bank.example/fints"
              product_id: "p"
            accounts:
              - iban: "DE89370400440532013000"
            sync:
              enabled: false
            """
        ),
        encoding="utf-8",
    )


def test_fetch_scheduler_start_shutdown(tmp_path: Path) -> None:
    cfg_path = tmp_path / "config.yaml"
    _write_minimal_config(cfg_path)
    cfg = load_config(cfg_path)
    state = AppState(cfg_path, cfg)
    sched = FetchScheduler(state)
    sched.start()
    try:
        assert sched._sched.running  # type: ignore[attr-defined]
    finally:
        sched.shutdown(wait=False)
