"""Tests for :mod:`fints_ledger.banking_client`."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from fints_ledger.banking_client import (
    _balance_response_to_anchor,
    _generate_demo_transactions_for_account,
)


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


def test_generate_demo_transactions_non_empty() -> None:
    iban = "DE89370400440532013000"
    txns = _generate_demo_transactions_for_account(iban, date(2026, 1, 1), rng_seed=123)
    assert txns
    assert all(t.account_iban == iban for t in txns)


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
