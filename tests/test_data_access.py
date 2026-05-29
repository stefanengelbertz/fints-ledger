"""Tests for :mod:`fints_ledger.analyzer.data_access`."""

from __future__ import annotations

import sqlite3
from datetime import date
from decimal import Decimal
from pathlib import Path

from fints_ledger.analyzer.data_access import TransactionReader
from fints_ledger.database import BalanceAnchor, TransactionDB

_IBAN = "DE89370400440532013000"


def test_reader_returns_none_when_db_missing(tmp_path: Path) -> None:
    reader = TransactionReader(tmp_path / "missing.db")
    try:
        assert reader.is_available() is False
        assert reader.get_latest_anchor(_IBAN) is None
    finally:
        reader.close()


def test_get_latest_anchor_returns_newest_for_account(tmp_path: Path) -> None:
    db_path = tmp_path / "tx.db"
    db = TransactionDB(db_path)
    try:
        db.insert_balance_anchor(_IBAN, date(2026, 3, 1), Decimal("100.00"))
        db.insert_balance_anchor(_IBAN, date(2026, 4, 1), Decimal("250.00"))
        # Same date as newest – tie-break must prefer the row inserted last.
        db.insert_balance_anchor(_IBAN, date(2026, 4, 1), Decimal("260.00"))
        # Anchor for an unrelated account must not leak in.
        db.insert_balance_anchor("DE44500105176123456789", date(2026, 5, 1), Decimal("999.99"))
    finally:
        db.close()

    reader = TransactionReader(db_path)
    try:
        anchor = reader.get_latest_anchor(_IBAN)
        assert isinstance(anchor, BalanceAnchor)
        assert anchor.account_iban == _IBAN
        assert anchor.anchor_date == date(2026, 4, 1)
        assert anchor.booked == Decimal("260.00")
        assert anchor.currency == "EUR"
        assert anchor.source == "fints_hksal"
        assert anchor.fetched_at  # populated by SQLite default

        assert reader.get_latest_anchor("DE99999999999999999999") is None
    finally:
        reader.close()


def test_get_latest_anchor_handles_pre_migration_db(tmp_path: Path) -> None:
    """A schema-v1 database (no ``balance_anchors`` table) must yield ``None``."""
    db_path = tmp_path / "legacy.db"
    conn = sqlite3.connect(str(db_path))
    try:
        conn.executescript(
            """
            CREATE TABLE transactions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                hash TEXT UNIQUE NOT NULL,
                account_iban TEXT NOT NULL,
                booking_date TEXT NOT NULL,
                amount TEXT NOT NULL
            );
            CREATE TABLE schema_info (version INTEGER NOT NULL);
            INSERT INTO schema_info (version) VALUES (1);
            """
        )
        conn.commit()
    finally:
        conn.close()

    reader = TransactionReader(db_path)
    try:
        assert reader.is_available() is True
        assert reader.get_latest_anchor(_IBAN) is None
    finally:
        reader.close()


def test_get_anchors_filters_range(tmp_path: Path) -> None:
    db_path = tmp_path / "tx.db"
    db = TransactionDB(db_path)
    try:
        db.insert_balance_anchor(_IBAN, date(2026, 1, 1), Decimal("1"))
        db.insert_balance_anchor(_IBAN, date(2026, 6, 1), Decimal("2"))
        db.insert_balance_anchor(_IBAN, date(2026, 12, 1), Decimal("3"))
    finally:
        db.close()

    reader = TransactionReader(db_path)
    try:
        mid = reader.get_anchors(_IBAN, date(2026, 3, 1), date(2026, 9, 1))
        assert len(mid) == 1
        assert mid[0].anchor_date == date(2026, 6, 1)
        assert len(reader.get_anchors(_IBAN, None, None)) == 3
    finally:
        reader.close()
