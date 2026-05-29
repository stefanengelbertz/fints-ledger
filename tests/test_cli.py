"""Smoke tests for the all-in-one launcher."""

from __future__ import annotations


def test_cli_main_is_callable() -> None:
    from fints_ledger.cli import main

    assert callable(main)


def test_cli_setup_logging_import() -> None:
    import tempfile
    from pathlib import Path
    from textwrap import dedent

    from fints_ledger.cli import setup_logging
    from fints_ledger.config import load_config

    tmp = Path(tempfile.mkdtemp()) / "c.yaml"
    tmp.write_text(
        dedent(
            """
            fints:
              blz: "12345678"
              endpoint: "https://bank.example/fints"
              product_id: "p"
            accounts:
              - iban: "DE89370400440532013000"
            """
        ),
        encoding="utf-8",
    )
    cfg = load_config(tmp)
    setup_logging(cfg)
