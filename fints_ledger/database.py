"""SQLite archive for FinTS Ledger banking transactions.

All write operations use explicit transactions so that a crash or error
never leaves the database in an inconsistent state.  Duplicate detection
relies on a SHA-256 hash computed from the core transaction fields.
"""

from __future__ import annotations

import csv
import hashlib
import json
import logging
import os
import shutil
import sqlite3
import tempfile
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

_SCHEMA_VERSION = 2

_SCHEMA_SQL = """\
CREATE TABLE IF NOT EXISTS transactions (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    hash            TEXT    UNIQUE NOT NULL,
    account_iban    TEXT    NOT NULL,
    booking_date    TEXT    NOT NULL,
    value_date      TEXT,
    amount          TEXT    NOT NULL,
    currency        TEXT    DEFAULT 'EUR',
    purpose         TEXT,
    booking_text    TEXT,
    applicant_name  TEXT,
    applicant_iban  TEXT,
    applicant_bic   TEXT,
    end_to_end_ref  TEXT,
    raw_data        TEXT,
    fetched_at      TEXT    DEFAULT (datetime('now')),
    created_at      TEXT    DEFAULT (datetime('now'))
);

CREATE INDEX IF NOT EXISTS idx_transactions_booking_date ON transactions(booking_date);
CREATE INDEX IF NOT EXISTS idx_transactions_account      ON transactions(account_iban);
CREATE INDEX IF NOT EXISTS idx_transactions_hash         ON transactions(hash);

CREATE TABLE IF NOT EXISTS fetch_log (
    id                    INTEGER PRIMARY KEY AUTOINCREMENT,
    account_iban          TEXT    NOT NULL,
    fetch_date            TEXT    DEFAULT (datetime('now')),
    from_date             TEXT,
    to_date               TEXT,
    transactions_fetched  INTEGER,
    transactions_new      INTEGER,
    status                TEXT
);

CREATE TABLE IF NOT EXISTS balance_anchors (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    account_iban  TEXT    NOT NULL,
    anchor_date   TEXT    NOT NULL,
    booked        TEXT    NOT NULL,
    currency      TEXT    DEFAULT 'EUR',
    source        TEXT    DEFAULT 'fints_hksal',
    fetched_at    TEXT    DEFAULT (datetime('now'))
);

CREATE INDEX IF NOT EXISTS idx_balance_anchors_iban_date
    ON balance_anchors(account_iban, anchor_date);

CREATE TABLE IF NOT EXISTS schema_info (
    version INTEGER NOT NULL
);
"""

# Step-wise migrations applied to bring an existing database to
# ``_SCHEMA_VERSION``. Keys are the target version; the value is executed by
# ``executescript`` and must be idempotent (use ``CREATE … IF NOT EXISTS``)
# so that re-running a partially applied migration is safe.
_MIGRATIONS: dict[int, str] = {
    2: """
        CREATE TABLE IF NOT EXISTS balance_anchors (
            id            INTEGER PRIMARY KEY AUTOINCREMENT,
            account_iban  TEXT    NOT NULL,
            anchor_date   TEXT    NOT NULL,
            booked        TEXT    NOT NULL,
            currency      TEXT    DEFAULT 'EUR',
            source        TEXT    DEFAULT 'fints_hksal',
            fetched_at    TEXT    DEFAULT (datetime('now'))
        );
        CREATE INDEX IF NOT EXISTS idx_balance_anchors_iban_date
            ON balance_anchors(account_iban, anchor_date);
    """,
}


@dataclass(frozen=True)
class BalanceAnchor:
    """A snapshot of the account's booked balance on a specific date.

    Anchors are created from FinTS HKSAL/HISAL responses and serve as the
    starting point for the analyzer's absolute balance reconstruction.
    """

    account_iban: str
    anchor_date: date
    booked: Decimal
    currency: str = "EUR"
    source: str = "fints_hksal"
    fetched_at: str | None = None


@dataclass
class Transaction:
    account_iban: str
    booking_date: date
    value_date: date | None
    amount: Decimal
    currency: str
    purpose: str
    booking_text: str
    applicant_name: str
    applicant_iban: str
    applicant_bic: str
    end_to_end_ref: str
    raw_data: dict[str, Any] | None = None

    @property
    def hash(self) -> str:
        """Deterministic SHA-256 over the identifying fields."""
        parts = "|".join(
            str(v) if v is not None else ""
            for v in (
                self.account_iban,
                self.booking_date.isoformat() if self.booking_date else "",
                self.value_date.isoformat() if self.value_date else "",
                self.amount,
                self.currency,
                self.purpose,
                self.booking_text,
                self.applicant_name,
                self.applicant_iban,
            )
        )
        return hashlib.sha256(parts.encode("utf-8")).hexdigest()


class TransactionDB:
    """Manages the SQLite transaction archive."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        db_path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(str(db_path), isolation_level=None)
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._conn.execute("PRAGMA foreign_keys=ON")
        self._ensure_schema()

    def _ensure_schema(self) -> None:
        cur = self._conn.cursor()
        cur.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='schema_info'")
        if cur.fetchone() is None:
            cur.executescript(_SCHEMA_SQL)
            cur.execute("INSERT INTO schema_info (version) VALUES (?)", (_SCHEMA_VERSION,))
            logger.info("Database schema created (version %d).", _SCHEMA_VERSION)
            return

        cur.execute("SELECT version FROM schema_info LIMIT 1")
        row = cur.fetchone()
        current = int(row[0]) if row and row[0] is not None else 0

        for target in sorted(_MIGRATIONS):
            if current >= target:
                continue
            logger.info("Migrating database schema %d -> %d", current, target)
            cur.executescript(_MIGRATIONS[target])
            cur.execute("UPDATE schema_info SET version = ?", (target,))
            current = target

    def backup(self) -> Path | None:
        """Create a backup copy of the database file. Returns the backup path."""
        if not self.db_path.exists():
            return None
        backup_path = self.db_path.with_suffix(".db.bak")
        shutil.copy2(str(self.db_path), str(backup_path))
        logger.debug("Database backed up to %s", backup_path)
        return backup_path

    def insert_transactions(self, transactions: Sequence[Transaction]) -> tuple[int, int]:
        """Insert transactions, skipping duplicates.

        Returns ``(total_received, newly_inserted)``.
        """
        if not transactions:
            return 0, 0

        new_count = 0
        cur = self._conn.cursor()
        cur.execute("BEGIN")
        try:
            for txn in transactions:
                txn_hash = txn.hash
                cur.execute("SELECT 1 FROM transactions WHERE hash = ?", (txn_hash,))
                if cur.fetchone() is not None:
                    continue

                raw_json = json.dumps(txn.raw_data, default=str) if txn.raw_data else None
                cur.execute(
                    """INSERT INTO transactions
                       (hash, account_iban, booking_date, value_date, amount,
                        currency, purpose, booking_text, applicant_name,
                        applicant_iban, applicant_bic, end_to_end_ref, raw_data)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    (
                        txn_hash,
                        txn.account_iban,
                        txn.booking_date.isoformat() if txn.booking_date else None,
                        txn.value_date.isoformat() if txn.value_date else None,
                        str(txn.amount),
                        txn.currency,
                        txn.purpose,
                        txn.booking_text,
                        txn.applicant_name,
                        txn.applicant_iban,
                        txn.applicant_bic,
                        txn.end_to_end_ref,
                        raw_json,
                    ),
                )
                new_count += 1
            cur.execute("COMMIT")
        except Exception:
            cur.execute("ROLLBACK")
            logger.error("Transaction insert rolled back due to error.")
            raise

        logger.info(
            "Inserted %d new transactions (received %d, %d duplicates skipped).",
            new_count,
            len(transactions),
            len(transactions) - new_count,
        )
        return len(transactions), new_count

    def log_fetch(
        self,
        account_iban: str,
        from_date: date | None,
        to_date: date | None,
        fetched: int,
        new: int,
        status: str,
    ) -> None:
        self._conn.execute(
            """INSERT INTO fetch_log
               (account_iban, from_date, to_date, transactions_fetched, transactions_new, status)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (
                account_iban,
                from_date.isoformat() if from_date else None,
                to_date.isoformat() if to_date else None,
                fetched,
                new,
                status,
            ),
        )

    def insert_balance_anchor(
        self,
        account_iban: str,
        anchor_date: date,
        booked: Decimal,
        currency: str = "EUR",
        source: str = "fints_hksal",
    ) -> int:
        """Persist a balance snapshot. Returns the new row id.

        Multiple anchors per (iban, date) are allowed so that re-fetching
        the same day keeps a small history; ``get_latest_anchor`` always
        returns the most recently inserted snapshot.
        """
        cur = self._conn.execute(
            """INSERT INTO balance_anchors
                   (account_iban, anchor_date, booked, currency, source)
               VALUES (?, ?, ?, ?, ?)""",
            (
                account_iban,
                anchor_date.isoformat(),
                str(booked),
                currency,
                source,
            ),
        )
        return int(cur.lastrowid or 0)

    def get_latest_anchor(self, account_iban: str) -> BalanceAnchor | None:
        """Return the most recent balance anchor for *account_iban*, or ``None``."""
        cur = self._conn.execute(
            """SELECT account_iban, anchor_date, booked, currency, source, fetched_at
               FROM balance_anchors
               WHERE account_iban = ?
               ORDER BY anchor_date DESC, id DESC
               LIMIT 1""",
            (account_iban,),
        )
        row = cur.fetchone()
        if row is None:
            return None
        return BalanceAnchor(
            account_iban=row[0],
            anchor_date=date.fromisoformat(row[1]),
            booked=Decimal(row[2]),
            currency=row[3] or "EUR",
            source=row[4] or "fints_hksal",
            fetched_at=row[5],
        )

    def get_latest_booking_date(self, account_iban: str) -> date | None:
        """Return the most recent booking_date for *account_iban*, or ``None``."""
        cur = self._conn.execute(
            "SELECT MAX(booking_date) FROM transactions WHERE account_iban = ?",
            (account_iban,),
        )
        row = cur.fetchone()
        if row and row[0]:
            return date.fromisoformat(row[0])
        return None

    def get_latest_fetch_log(self) -> dict[str, Any] | None:
        """Return the most recent ``fetch_log`` row as a dict, or ``None`` if empty."""
        cur = self._conn.execute(
            """SELECT id, account_iban, fetch_date, from_date, to_date,
                      transactions_fetched, transactions_new, status
               FROM fetch_log ORDER BY id DESC LIMIT 1"""
        )
        row = cur.fetchone()
        if row is None:
            return None
        return {
            "id": row[0],
            "account_iban": row[1],
            "fetch_date": row[2],
            "from_date": row[3],
            "to_date": row[4],
            "transactions_fetched": row[5],
            "transactions_new": row[6],
            "status": row[7],
        }

    def export_csv(self, csv_path: Path) -> int:
        """Atomically export all transactions to a CSV file.

        Writes to a temporary file first, then renames to avoid partial writes.
        Returns the number of rows exported.
        """
        csv_path.parent.mkdir(parents=True, exist_ok=True)

        cur = self._conn.execute(
            """SELECT account_iban, booking_date, value_date, amount, currency,
                      purpose, booking_text, applicant_name, applicant_iban,
                      applicant_bic, end_to_end_ref
               FROM transactions ORDER BY booking_date, id"""
        )

        columns = [
            "account_iban",
            "booking_date",
            "value_date",
            "amount",
            "currency",
            "purpose",
            "booking_text",
            "applicant_name",
            "applicant_iban",
            "applicant_bic",
            "end_to_end_ref",
        ]

        fd, tmp_path = tempfile.mkstemp(dir=str(csv_path.parent), suffix=".tmp", prefix=".txn_")
        try:
            count = 0
            with os.fdopen(fd, "w", newline="", encoding="utf-8") as fh:
                writer = csv.writer(fh)
                writer.writerow(columns)
                for row in cur:
                    writer.writerow(row)
                    count += 1
            os.replace(tmp_path, str(csv_path))
        except Exception:
            if os.path.exists(tmp_path):
                os.unlink(tmp_path)
            raise

        logger.info("Exported %d transactions to %s", count, csv_path)
        return count

    def close(self) -> None:
        self._conn.close()
