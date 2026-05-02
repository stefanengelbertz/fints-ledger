"""Tests for chart helpers in :mod:`fints_ledger.analyzer.charts`."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from fints_ledger.analyzer.charts import _anchor_offset
from fints_ledger.database import BalanceAnchor


def _events() -> list[tuple[date, Decimal, str]]:
    return [
        (date(2026, 1, 10), Decimal("500.00"), "txn"),
        (date(2026, 2, 5), Decimal("-120.00"), "txn"),
        (date(2026, 3, 1), Decimal("-30.00"), "txn"),
        # Future planned invest must NOT contribute to the offset.
        (date(2026, 5, 15), Decimal("-200.00"), "inv"),
    ]


def test_anchor_offset_zero_when_no_anchor() -> None:
    assert _anchor_offset(_events(), None) == Decimal("0")


def test_anchor_offset_pins_curve_to_anchor_value() -> None:
    # Cumulative at 2026-03-01 (txn-only): 500 - 120 - 30 = 350.
    # Bank reports 1234.56 on the same day -> offset must lift the line by 884.56.
    anchor = BalanceAnchor(
        account_iban="DE89370400440532013000",
        anchor_date=date(2026, 3, 1),
        booked=Decimal("1234.56"),
    )
    assert _anchor_offset(_events(), anchor) == Decimal("884.56")


def test_anchor_offset_ignores_events_after_anchor_date() -> None:
    # Anchor sits between the first and second transaction.
    anchor = BalanceAnchor(
        account_iban="DE89370400440532013000",
        anchor_date=date(2026, 1, 31),
        booked=Decimal("700.00"),
    )
    # Only the 2026-01-10 transaction (+500) is on or before the anchor.
    # offset = 700 - 500 = 200.
    assert _anchor_offset(_events(), anchor) == Decimal("200.00")


def test_anchor_offset_ignores_planned_invests() -> None:
    # Anchor far in the future after the planned invest – the planned invest
    # must still NOT contribute, because the booked balance only reflects
    # actual bookings.
    anchor = BalanceAnchor(
        account_iban="DE89370400440532013000",
        anchor_date=date(2027, 1, 1),
        booked=Decimal("500.00"),
    )
    # Cumulative txn-only: 500 - 120 - 30 = 350. offset = 500 - 350 = 150.
    assert _anchor_offset(_events(), anchor) == Decimal("150.00")
