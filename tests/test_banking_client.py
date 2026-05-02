"""Tests for :mod:`fints_ledger.banking_client`."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from fints_ledger.banking_client import (
    FetchResult,
    _balance_response_to_anchor,
    fetch_transactions,
)
from fints_ledger.config import get_demo_config
from fints_ledger.database import BalanceAnchor


def test_demo_fetch_returns_anchor_per_configured_account() -> None:
    cfg = get_demo_config()
    result = fetch_transactions(cfg, "demo", "demo")

    assert isinstance(result, FetchResult)
    expected_ibans = {a.iban for a in cfg.accounts}
    assert set(result.transactions.keys()) == expected_ibans
    assert set(result.anchors.keys()) == expected_ibans

    today = date.today()
    for i, acct in enumerate(cfg.accounts):
        txns = result.transactions[acct.iban]
        anchor = result.anchors[acct.iban]

        assert isinstance(anchor, BalanceAnchor)
        assert anchor.account_iban == acct.iban
        assert anchor.anchor_date == today
        assert anchor.currency == "EUR"
        assert anchor.source == "demo"

        # booked = opening + sum(amounts); opening grows per account index.
        opening = Decimal("1000.00") + Decimal(i) * Decimal("250.00")
        expected_booked = opening + sum((t.amount for t in txns), start=Decimal("0"))
        assert anchor.booked == expected_booked


def test_demo_fetch_is_deterministic_across_calls() -> None:
    cfg = get_demo_config()
    a = fetch_transactions(cfg, "demo", "demo")
    b = fetch_transactions(cfg, "demo", "demo")

    assert a.anchors.keys() == b.anchors.keys()
    for iban in a.anchors:
        assert a.anchors[iban].booked == b.anchors[iban].booked


class _FakeAmount:
    def __init__(self, amount: str, currency: str = "EUR") -> None:
        self.amount = Decimal(amount)
        self.currency = currency


class _FakeBalance:
    def __init__(
        self,
        amount: _FakeAmount,
        bdate: date,
        status: str = "C",
    ) -> None:
        self.amount = amount
        self.date = bdate
        self.status = status


def test_balance_response_credit_amount_is_preserved() -> None:
    raw = _FakeBalance(_FakeAmount("4567.89"), date(2026, 4, 1))

    anchor = _balance_response_to_anchor("DE89370400440532013000", raw, fallback_date=date(2026, 4, 27))

    assert anchor is not None
    assert anchor.booked == Decimal("4567.89")
    assert anchor.currency == "EUR"
    assert anchor.anchor_date == date(2026, 4, 1)
    assert anchor.source == "fints_hksal"


def test_balance_response_debit_status_negates_amount() -> None:
    raw = _FakeBalance(_FakeAmount("123.45"), date(2026, 4, 1), status="D")

    anchor = _balance_response_to_anchor("DE89370400440532013000", raw, fallback_date=date(2026, 4, 27))

    assert anchor is not None
    assert anchor.booked == Decimal("-123.45")


def test_balance_response_uses_fallback_date_when_missing() -> None:
    class _NoDate:
        amount = _FakeAmount("10.00")
        status = "C"
        date = None

    anchor = _balance_response_to_anchor("DE89370400440532013000", _NoDate(), fallback_date=date(2026, 4, 27))

    assert anchor is not None
    assert anchor.anchor_date == date(2026, 4, 27)


def test_balance_response_returns_none_for_missing_amount() -> None:
    class _NoAmount:
        amount = None

    anchor = _balance_response_to_anchor(
        "DE89370400440532013000", _NoAmount(), fallback_date=date(2026, 4, 27)
    )

    assert anchor is None
