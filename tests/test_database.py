"""Tests for :mod:`fints_ledger.database`."""

from __future__ import annotations

import csv
from datetime import date
from decimal import Decimal
from pathlib import Path

from fints_ledger.database import Transaction, TransactionDB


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
