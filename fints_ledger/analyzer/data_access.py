"""Read-only access to the FinTS Ledger transaction archive (SQLite)."""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any

from fints_ledger.database import BalanceAnchor


def _read_only_connection_uri(db_path: Path) -> str:
    """Build a SQLite URI that opens the database in read-only mode."""
    resolved = db_path.expanduser().resolve()
    return f"{resolved.as_uri()}?mode=ro"


@dataclass(frozen=True)
class AccountSummary:
    """Per-account aggregates derived from stored transactions and anchors."""

    iban: str
    transaction_count: int
    first_booking_date: date | None
    last_booking_date: date | None
    first_anchor_date: date | None = None
    last_anchor_date: date | None = None


class TransactionReader:
    """Query ``transactions.db`` without write access."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        if not db_path.exists():
            self._conn = None
            return
        self._conn = sqlite3.connect(
            _read_only_connection_uri(db_path),
            uri=True,
            check_same_thread=False,
        )
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA query_only=ON")

    def close(self) -> None:
        if self._conn is not None:
            self._conn.close()
            self._conn = None

    def is_available(self) -> bool:
        return self._conn is not None

    def get_account_summaries(self) -> list[AccountSummary]:
        """Return one summary row per distinct ``account_iban``."""
        if self._conn is None:
            return []
        cur = self._conn.execute(
            """
            SELECT t.account_iban AS iban,
                   COUNT(*) AS cnt,
                   MIN(t.booking_date) AS first_d,
                   MAX(t.booking_date) AS last_d,
                   (SELECT MIN(b.anchor_date) FROM balance_anchors b
                    WHERE b.account_iban = t.account_iban) AS first_anchor,
                   (SELECT MAX(b.anchor_date) FROM balance_anchors b
                    WHERE b.account_iban = t.account_iban) AS last_anchor
            FROM transactions t
            GROUP BY t.account_iban
            ORDER BY t.account_iban
            """
        )
        rows: list[AccountSummary] = []
        for r in cur.fetchall():
            rows.append(
                AccountSummary(
                    iban=r["iban"],
                    transaction_count=int(r["cnt"]),
                    first_booking_date=(date.fromisoformat(r["first_d"]) if r["first_d"] else None),
                    last_booking_date=(date.fromisoformat(r["last_d"]) if r["last_d"] else None),
                    first_anchor_date=(date.fromisoformat(r["first_anchor"]) if r["first_anchor"] else None),
                    last_anchor_date=(date.fromisoformat(r["last_anchor"]) if r["last_anchor"] else None),
                )
            )
        return rows

    def get_latest_anchor(self, account_iban: str) -> BalanceAnchor | None:
        """Return the most recent :class:`BalanceAnchor` for *account_iban*.

        Returns ``None`` when the database has not yet been migrated to schema
        v2 (no ``balance_anchors`` table) or no anchor has been stored for the
        requested account.
        """
        if self._conn is None:
            return None
        try:
            cur = self._conn.execute(
                """
                SELECT account_iban, anchor_date, booked, currency, source, fetched_at
                FROM balance_anchors
                WHERE account_iban = ?
                ORDER BY anchor_date DESC, id DESC
                LIMIT 1
                """,
                (account_iban,),
            )
        except sqlite3.OperationalError:
            # Pre-migration database (schema < 2) – behave as if no anchor exists.
            return None

        row = cur.fetchone()
        if row is None:
            return None
        return BalanceAnchor(
            account_iban=row["account_iban"],
            anchor_date=date.fromisoformat(row["anchor_date"]),
            booked=Decimal(row["booked"]),
            currency=row["currency"] or "EUR",
            source=row["source"] or "fints_hksal",
            fetched_at=row["fetched_at"],
        )

    def get_anchors(
        self,
        account_iban: str,
        date_from: date | None = None,
        date_to: date | None = None,
    ) -> list[BalanceAnchor]:
        """Return balance anchors for *account_iban*, ordered by date then id."""
        if self._conn is None:
            return []
        try:
            clauses = ["account_iban = ?"]
            params: list[Any] = [account_iban]
            if date_from is not None:
                clauses.append("anchor_date >= ?")
                params.append(date_from.isoformat())
            if date_to is not None:
                clauses.append("anchor_date <= ?")
                params.append(date_to.isoformat())
            where_sql = " AND ".join(clauses)
            cur = self._conn.execute(
                f"""SELECT account_iban, anchor_date, booked, currency, source, fetched_at
                    FROM balance_anchors
                    WHERE {where_sql}
                    ORDER BY anchor_date ASC, id ASC""",
                params,
            )
        except sqlite3.OperationalError:
            return []
        out: list[BalanceAnchor] = []
        for row in cur.fetchall():
            out.append(
                BalanceAnchor(
                    account_iban=row["account_iban"],
                    anchor_date=date.fromisoformat(row["anchor_date"]),
                    booked=Decimal(row["booked"]),
                    currency=row["currency"] or "EUR",
                    source=row["source"] or "fints_hksal",
                    fetched_at=row["fetched_at"],
                )
            )
        return out

    def count_anchors(self, account_iban: str) -> int:
        """Return number of stored balance anchors for *account_iban*."""
        if self._conn is None:
            return 0
        try:
            cur = self._conn.execute(
                "SELECT COUNT(*) FROM balance_anchors WHERE account_iban = ?",
                (account_iban,),
            )
            row = cur.fetchone()
            return int(row[0]) if row and row[0] is not None else 0
        except sqlite3.OperationalError:
            return 0

    def get_latest_fetch_log(self) -> dict[str, Any] | None:
        """Return the latest ``fetch_log`` row or ``None`` (read-only)."""
        if self._conn is None:
            return None
        try:
            cur = self._conn.execute(
                """SELECT id, account_iban, fetch_date, from_date, to_date,
                          transactions_fetched, transactions_new, status
                   FROM fetch_log ORDER BY id DESC LIMIT 1"""
            )
        except sqlite3.OperationalError:
            return None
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

    def get_transactions(
        self,
        account_iban: str,
        date_from: date | None = None,
        date_to: date | None = None,
    ) -> list[dict[str, Any]]:
        """Return archived transactions for *account_iban*, optionally date-filtered."""
        if self._conn is None:
            return []

        clauses = ["account_iban = ?"]
        params: list[Any] = [account_iban]
        if date_from is not None:
            clauses.append("booking_date >= ?")
            params.append(date_from.isoformat())
        if date_to is not None:
            clauses.append("booking_date <= ?")
            params.append(date_to.isoformat())

        where_sql = " AND ".join(clauses)
        sql = f"""
            SELECT id, booking_date, value_date, amount, currency, purpose,
                   booking_text, applicant_name, applicant_iban, applicant_bic,
                   end_to_end_ref
            FROM transactions
            WHERE {where_sql}
            ORDER BY booking_date, id
        """
        cur = self._conn.execute(sql, params)
        out: list[dict[str, Any]] = []
        for row in cur.fetchall():
            out.append(
                {
                    "row_kind": "transaction",
                    "id": row["id"],
                    "booking_date": row["booking_date"],
                    "value_date": row["value_date"],
                    "amount": row["amount"],
                    "currency": row["currency"],
                    "purpose": row["purpose"] or "",
                    "booking_text": row["booking_text"] or "",
                    "applicant_name": row["applicant_name"] or "",
                    "applicant_iban": row["applicant_iban"] or "",
                    "applicant_bic": row["applicant_bic"] or "",
                    "end_to_end_ref": row["end_to_end_ref"] or "",
                }
            )
        return out

    def get_balance_series(
        self,
        account_iban: str,
        date_from: date | None = None,
        date_to: date | None = None,
    ) -> tuple[list[dict[str, Any]], Decimal]:
        """Return cumulative balance points inside the window and the end-of-window balance.

        Bookings strictly before *date_from* contribute to the starting balance for the
        plotted window (so the line reflects the real account trajectory). When
        *date_from* is ``None``, the baseline is zero before the earliest booking.
        """
        if self._conn is None:
            return [], Decimal("0")

        txns = self.get_transactions(account_iban, date_from=None, date_to=None)
        if not txns:
            return [], Decimal("0")

        baseline = Decimal("0")
        if date_from is not None:
            for t in txns:
                bd = date.fromisoformat(t["booking_date"])
                if bd < date_from:
                    baseline += Decimal(t["amount"])

        def _in_window(d: str) -> bool:
            bd = date.fromisoformat(d)
            if date_from is not None and bd < date_from:
                return False
            if date_to is not None and bd > date_to:
                return False
            return True

        filtered = [t for t in txns if _in_window(t["booking_date"])]
        if not filtered:
            return [], baseline

        points: list[dict[str, Any]] = []
        running = baseline
        for t in filtered:
            running += Decimal(t["amount"])
            points.append(
                {
                    "booking_date": t["booking_date"],
                    "balance": str(running),
                    "label": (t["applicant_name"] or t["purpose"] or "").strip() or "—",
                }
            )
        return points, running
