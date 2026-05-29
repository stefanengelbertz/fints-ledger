"""Unit tests for the ag-grid column definitions / row-flattening helpers."""

from __future__ import annotations

from decimal import Decimal

from fints_ledger.analyzer.tables import (
    OPTIONAL_TXN_COLUMNS,
    build_transaction_columns,
    build_transaction_table_data,
)


def test_default_columns_returned() -> None:
    cols = build_transaction_columns(None)
    fields = [c["field"] for c in cols]
    assert fields == ["booking_date", "entry_type", "amount", "currency"]


def test_optional_columns_appended_in_order() -> None:
    cols = build_transaction_columns(["applicant_name", "purpose"])
    fields = [c["field"] for c in cols]
    # OPTIONAL_TXN_COLUMNS preserves source order; result must follow that order,
    # not the user-supplied order.
    assert fields == [
        "booking_date",
        "entry_type",
        "amount",
        "currency",
        "purpose",
        "applicant_name",
    ]


def test_unknown_optional_column_ignored() -> None:
    cols = build_transaction_columns(["bogus"])
    fields = [c["field"] for c in cols]
    assert fields == ["booking_date", "entry_type", "amount", "currency"]


def test_amount_column_carries_cell_class_rules() -> None:
    cols = build_transaction_columns(None)
    amount = next(c for c in cols if c["field"] == "amount")
    assert amount["type"] == "rightAligned"
    assert "cellClassRules" in amount
    rules = amount["cellClassRules"]
    assert "txn-amount-positive" in rules
    assert "txn-amount-negative" in rules


def test_amount_value_formatter_is_clientside_function() -> None:
    cols = build_transaction_columns(None)
    amount = next(c for c in cols if c["field"] == "amount")
    formatter = amount["valueFormatter"]
    assert isinstance(formatter, dict)
    assert "function" in formatter
    assert "toLocaleString" in formatter["function"]


def test_build_transaction_table_data_flattens_minimal_row() -> None:
    merged = [
        {
            "booking_date": "2025-01-15",
            "entry_type": "Transaction",
            "amount": "12.34",
            "currency": "EUR",
            "purpose": "Salary",
            "applicant_name": "Acme",
        }
    ]
    rows = build_transaction_table_data(merged, None)
    assert len(rows) == 1
    row = rows[0]
    assert row["booking_date"] == "2025-01-15"
    assert row["entry_type"] == "Transaction"
    assert row["amount"] == 12.34
    assert row["currency"] == "EUR"
    assert "purpose" not in row


def test_build_transaction_table_data_includes_visible_optional() -> None:
    merged = [
        {
            "booking_date": "2025-01-15",
            "entry_type": "Transaction",
            "amount": "12.34",
            "currency": "EUR",
            "purpose": "Salary",
            "applicant_name": "Acme",
        }
    ]
    rows = build_transaction_table_data(merged, ["purpose"])
    assert rows[0]["purpose"] == "Salary"


def test_amount_is_converted_to_float() -> None:
    merged = [
        {
            "booking_date": "2025-01-15",
            "entry_type": "Transaction",
            "amount": str(Decimal("-99.99")),
            "currency": "EUR",
        }
    ]
    rows = build_transaction_table_data(merged, None)
    assert isinstance(rows[0]["amount"], float)
    assert rows[0]["amount"] == -99.99


def test_optional_columns_metadata_is_stable() -> None:
    keys = [m["key"] for m in OPTIONAL_TXN_COLUMNS]
    assert "purpose" in keys
    assert "applicant_name" in keys
