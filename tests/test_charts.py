"""Tests for :mod:`fints_ledger.analyzer.charts`."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from pathlib import Path

import plotly.graph_objects as go

from fints_ledger.analyzer.charts import build_balance_figure, empty_figure
from fints_ledger.analyzer.data_access import TransactionReader
from fints_ledger.analyzer.invest_store import InvestStore
from fints_ledger.database import Transaction, TransactionDB


def test_empty_figure_has_layout() -> None:
    fig = empty_figure("hello")
    assert isinstance(fig, go.Figure)
    title = fig.layout.title
    text = getattr(title, "text", None) if title is not None else None
    assert text == "hello"


def test_build_balance_figure_requires_anchors(tmp_path: Path) -> None:
    db_path = tmp_path / "tx.db"
    db = TransactionDB(db_path)
    iban = "DE89370400440532013000"
    try:
        db.insert_transactions(
            [
                Transaction(
                    account_iban=iban,
                    booking_date=date(2026, 1, 5),
                    value_date=date(2026, 1, 5),
                    amount=Decimal("10.00"),
                    currency="EUR",
                    purpose="x",
                    booking_text="",
                    applicant_name="",
                    applicant_iban="",
                    applicant_bic="",
                    end_to_end_ref="",
                )
            ]
        )
    finally:
        db.close()

    reader = TransactionReader(db_path)
    inv = InvestStore(tmp_path / "inv.db")
    try:
        fig = build_balance_figure(reader, inv, iban, date(2026, 1, 1), date(2026, 2, 1))
        title = fig.layout.title
        ttext = getattr(title, "text", "") if title is not None else ""
        assert "No balance snapshots" in (ttext or "")
    finally:
        reader.close()
        inv.close()


def test_build_balance_figure_anchor_step_and_future(tmp_path: Path) -> None:
    db_path = tmp_path / "tx.db"
    db = TransactionDB(db_path)
    iban = "DE89370400440532013000"
    try:
        db.insert_balance_anchor(iban, date(2026, 1, 10), Decimal("1000.00"))
        db.insert_balance_anchor(iban, date(2026, 1, 20), Decimal("900.00"))
    finally:
        db.close()

    reader = TransactionReader(db_path)
    inv = InvestStore(tmp_path / "inv.db")
    try:
        fig = build_balance_figure(reader, inv, iban, date(2026, 1, 1), date(2026, 12, 31))
        names = [t.name for t in fig.data]
        assert "Booked (anchors)" in names
        assert any("Planned" in n for n in names)
    finally:
        reader.close()
        inv.close()
