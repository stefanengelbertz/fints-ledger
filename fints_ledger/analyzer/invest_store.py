"""SQLite persistence for planned investments (``invests.db``)."""

from __future__ import annotations

import sqlite3
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

_SCHEMA_SQL = """\
CREATE TABLE IF NOT EXISTS invests (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    name         TEXT    NOT NULL,
    date         TEXT    NOT NULL,
    amount       TEXT    NOT NULL,
    currency     TEXT    DEFAULT 'EUR',
    account_iban TEXT    NOT NULL,
    active       INTEGER NOT NULL DEFAULT 1,
    created_at   TEXT    DEFAULT (datetime('now')),
    updated_at   TEXT    DEFAULT (datetime('now'))
);

CREATE INDEX IF NOT EXISTS idx_invests_account ON invests(account_iban);
CREATE INDEX IF NOT EXISTS idx_invests_date ON invests(date);
"""


class InvestStore:
    """CRUD access to planned investments."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        db_path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(str(db_path), isolation_level=None, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._conn.execute("PRAGMA foreign_keys=ON")
        self._conn.executescript(_SCHEMA_SQL)

    def close(self) -> None:
        self._conn.close()

    def _row_to_dict(self, row: sqlite3.Row) -> dict[str, Any]:
        return {
            "id": int(row["id"]),
            "name": row["name"],
            "date": row["date"],
            "amount": row["amount"],
            "currency": row["currency"] or "EUR",
            "account_iban": row["account_iban"],
            "active": bool(int(row["active"])),
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
        }

    def list_for_account(
        self,
        account_iban: str,
        *,
        include_inactive: bool = True,
        date_from: date | None = None,
        date_to: date | None = None,
    ) -> list[dict[str, Any]]:
        """Return invests for *account_iban*, optionally filtered by date and status."""
        clauses = ["account_iban = ?"]
        params: list[Any] = [account_iban]
        if not include_inactive:
            clauses.append("active = 1")
        if date_from is not None:
            clauses.append("date >= ?")
            params.append(date_from.isoformat())
        if date_to is not None:
            clauses.append("date <= ?")
            params.append(date_to.isoformat())
        where_sql = " AND ".join(clauses)
        cur = self._conn.execute(
            f"SELECT * FROM invests WHERE {where_sql} ORDER BY date, id",
            params,
        )
        return [self._row_to_dict(r) for r in cur.fetchall()]

    def get(self, invest_id: int) -> dict[str, Any] | None:
        cur = self._conn.execute("SELECT * FROM invests WHERE id = ?", (invest_id,))
        row = cur.fetchone()
        return self._row_to_dict(row) if row else None

    def create(
        self,
        *,
        name: str,
        planned_date: date,
        amount: Decimal,
        currency: str,
        account_iban: str,
        active: bool = True,
    ) -> int:
        cur = self._conn.cursor()
        cur.execute("BEGIN")
        try:
            cur.execute(
                """INSERT INTO invests (name, date, amount, currency, account_iban, active)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                (
                    name.strip(),
                    planned_date.isoformat(),
                    str(amount),
                    currency or "EUR",
                    account_iban,
                    1 if active else 0,
                ),
            )
            new_id = int(cur.execute("SELECT last_insert_rowid()").fetchone()[0])
            cur.execute("COMMIT")
        except Exception:
            cur.execute("ROLLBACK")
            raise
        return new_id

    def update(
        self,
        invest_id: int,
        *,
        name: str | None = None,
        planned_date: date | None = None,
        amount: Decimal | None = None,
        currency: str | None = None,
        account_iban: str | None = None,
        active: bool | None = None,
    ) -> None:
        fields: list[str] = []
        params: list[Any] = []
        if name is not None:
            fields.append("name = ?")
            params.append(name.strip())
        if planned_date is not None:
            fields.append("date = ?")
            params.append(planned_date.isoformat())
        if amount is not None:
            fields.append("amount = ?")
            params.append(str(amount))
        if currency is not None:
            fields.append("currency = ?")
            params.append(currency)
        if account_iban is not None:
            fields.append("account_iban = ?")
            params.append(account_iban)
        if active is not None:
            fields.append("active = ?")
            params.append(1 if active else 0)
        if not fields:
            return
        fields.append("updated_at = ?")
        params.append(datetime.now().isoformat(timespec="seconds"))
        params.append(invest_id)
        sql = f"UPDATE invests SET {', '.join(fields)} WHERE id = ?"
        self._conn.execute(sql, params)

    def delete(self, invest_id: int) -> None:
        self._conn.execute("DELETE FROM invests WHERE id = ?", (invest_id,))
