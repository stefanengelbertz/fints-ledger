"""Tests for :mod:`fints_ledger.database`."""

from __future__ import annotations

import csv
import sqlite3
from datetime import date
from decimal import Decimal
from pathlib import Path

from fints_ledger.database import BalanceAnchor, Transaction, TransactionDB


def _txn(
    *,
    iban: str = "DE89370400440532013000",
    booking: date = date(2026, 1, 15),
    amount: str = "-42.50",
    purpose: str = "Groceries",
) -> Transaction:
    return Transaction(
        account_iban=iban,
        booking_date=booking,
        value_date=booking,
        amount=Decimal(amount),
        currency="EUR",
        purpose=purpose,
        booking_text="SEPA",
        applicant_name="Store GmbH",
        applicant_iban="DE00000000000000000001",
        applicant_bic="TESTDEFF",
        end_to_end_ref="E2E-1",
    )


def test_transaction_hash_is_deterministic() -> None:
    a = _txn()
    b = _txn()
    assert a.hash == b.hash
    # Differing in any field must produce a different hash.
    c = _txn(amount="-42.51")
    assert a.hash != c.hash


def test_insert_dedup_and_latest_booking(tmp_path: Path) -> None:
    db = TransactionDB(tmp_path / "tx.db")
    try:
        t1 = _txn(booking=date(2026, 1, 10))
        t2 = _txn(booking=date(2026, 1, 20), purpose="Rent")
        dup = _txn(booking=date(2026, 1, 10))

        received, new = db.insert_transactions([t1, t2, dup])
        assert received == 3
        assert new == 2  # duplicate of t1 is skipped

        latest = db.get_latest_booking_date(t1.account_iban)
        assert latest == date(2026, 1, 20)

        other = db.get_latest_booking_date("DE99999999999999999999")
        assert other is None
    finally:
        db.close()


def test_backup_and_export_csv(tmp_path: Path) -> None:
    db_path = tmp_path / "tx.db"
    db = TransactionDB(db_path)
    try:
        db.insert_transactions([_txn(), _txn(booking=date(2026, 2, 1))])

        backup = db.backup()
        assert backup is not None
        assert backup.exists()
        assert backup.suffix == ".bak"

        csv_path = tmp_path / "out.csv"
        written = db.export_csv(csv_path)
        assert written == 2
    finally:
        db.close()

    with open(csv_path, newline="", encoding="utf-8") as fh:
        rows = list(csv.reader(fh))
    header, *data_rows = rows
    assert "amount" in header
    assert "booking_date" in header
    assert len(data_rows) == 2


def test_empty_insert_returns_zeros(tmp_path: Path) -> None:
    db = TransactionDB(tmp_path / "tx.db")
    try:
        assert db.insert_transactions([]) == (0, 0)
    finally:
        db.close()


def test_balance_anchor_roundtrip(tmp_path: Path) -> None:
    iban = "DE89370400440532013000"
    db = TransactionDB(tmp_path / "tx.db")
    try:
        assert db.get_latest_anchor(iban) is None

        rid = db.insert_balance_anchor(
            account_iban=iban,
            anchor_date=date(2026, 4, 1),
            booked=Decimal("1234.56"),
        )
        assert rid > 0

        latest = db.get_latest_anchor(iban)
        assert isinstance(latest, BalanceAnchor)
        assert latest.account_iban == iban
        assert latest.anchor_date == date(2026, 4, 1)
        assert latest.booked == Decimal("1234.56")
        assert latest.currency == "EUR"
        assert latest.source == "fints_hksal"
        assert latest.fetched_at  # populated by SQLite default
    finally:
        db.close()


def test_balance_anchor_latest_picks_newest(tmp_path: Path) -> None:
    iban = "DE89370400440532013000"
    db = TransactionDB(tmp_path / "tx.db")
    try:
        db.insert_balance_anchor(iban, date(2026, 3, 1), Decimal("100.00"))
        db.insert_balance_anchor(iban, date(2026, 4, 1), Decimal("250.00"))
        db.insert_balance_anchor(iban, date(2026, 2, 1), Decimal("50.00"))

        # Two anchors on the same (newest) date: the row inserted last must win.
        db.insert_balance_anchor(iban, date(2026, 4, 1), Decimal("260.00"))

        latest = db.get_latest_anchor(iban)
        assert latest is not None
        assert latest.anchor_date == date(2026, 4, 1)
        assert latest.booked == Decimal("260.00")

        # Different account is isolated.
        assert db.get_latest_anchor("DE99999999999999999999") is None
    finally:
        db.close()


def test_schema_migration_v1_to_v2_adds_balance_anchors(tmp_path: Path) -> None:
    """A pre-existing v1 database (without balance_anchors) must be upgraded."""
    db_path = tmp_path / "legacy.db"

    # Hand-craft a minimal v1 schema without the balance_anchors table.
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
            CREATE TABLE fetch_log (id INTEGER PRIMARY KEY AUTOINCREMENT);
            CREATE TABLE schema_info (version INTEGER NOT NULL);
            INSERT INTO schema_info (version) VALUES (1);
            """
        )
        conn.commit()
    finally:
        conn.close()

    db = TransactionDB(db_path)
    try:
        cur = db._conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='balance_anchors'")
        assert cur.fetchone() is not None, "migration must create balance_anchors"

        cur = db._conn.execute("SELECT version FROM schema_info LIMIT 1")
        assert cur.fetchone()[0] == 2

        rid = db.insert_balance_anchor("DE89370400440532013000", date(2026, 4, 1), Decimal("10.00"))
        assert rid > 0
    finally:
        db.close()
