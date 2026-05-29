"""Unit tests for the layout helpers — focus on the new DMC date-range unpacker."""

from __future__ import annotations

from datetime import date, datetime

from fints_ledger.analyzer.layout import parse_date_input, unpack_date_range


def test_unpack_date_range_none_returns_pair_of_none() -> None:
    assert unpack_date_range(None) == (None, None)


def test_unpack_date_range_empty_list_returns_pair_of_none() -> None:
    assert unpack_date_range([]) == (None, None)


def test_unpack_date_range_single_item_returns_pair_of_none() -> None:
    assert unpack_date_range(["2025-01-01"]) == (None, None)


def test_unpack_date_range_iso_strings() -> None:
    start, end = unpack_date_range(["2025-01-15", "2025-02-15"])
    assert start == date(2025, 1, 15)
    assert end == date(2025, 2, 15)


def test_unpack_date_range_tuple_input() -> None:
    start, end = unpack_date_range(("2025-01-15", "2025-02-15"))
    assert start == date(2025, 1, 15)
    assert end == date(2025, 2, 15)


def test_unpack_date_range_with_datetime_objects() -> None:
    start, end = unpack_date_range([datetime(2025, 1, 15, 8, 0), datetime(2025, 2, 15)])
    assert start == date(2025, 1, 15)
    assert end == date(2025, 2, 15)


def test_unpack_date_range_with_iso_datetime_strings() -> None:
    start, end = unpack_date_range(
        ["2025-01-15T00:00:00.000Z", "2025-02-15T12:34:56"]
    )
    assert start == date(2025, 1, 15)
    assert end == date(2025, 2, 15)


def test_unpack_date_range_with_none_endpoint() -> None:
    start, end = unpack_date_range(["2025-01-15", None])
    assert start == date(2025, 1, 15)
    assert end is None


def test_unpack_date_range_handles_empty_strings() -> None:
    start, end = unpack_date_range(["", ""])
    assert start is None
    assert end is None


def test_unpack_date_range_scalar_returns_single_day_pair() -> None:
    start, end = unpack_date_range("2025-03-01")
    assert start == date(2025, 3, 1)
    assert end == date(2025, 3, 1)


def test_parse_date_input_accepts_date_object() -> None:
    assert parse_date_input(date(2025, 1, 2)) == date(2025, 1, 2)


def test_parse_date_input_strips_whitespace_and_time_suffix() -> None:
    assert parse_date_input(" 2025-01-02T05:00:00 ") == date(2025, 1, 2)
