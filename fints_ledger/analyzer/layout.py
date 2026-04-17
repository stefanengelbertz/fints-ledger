"""Layout shell for the Transaction Analyser.

This module orchestrates the top-level page layout: header, filter cards,
and the tabbed content area. UI sub-modules handle the details:

* :mod:`fints_ledger.analyzer.tables` — ``DataTable`` column specs,
  row-flattening, conditional styles, and the planned-invests HTML table.
* :mod:`fints_ledger.analyzer.forms` — planned-invests add/edit form.
* :mod:`fints_ledger.analyzer.tabs` — per-tab content builders.

Helpers used by callbacks (``parse_date_input``, ``account_dropdown_options``,
``quick_range_dates``) live here and are re-exported from the analyzer
subpackage for convenience. Table helpers are also re-exported so existing
imports via ``fints_ledger.analyzer.layout`` keep working.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Any

import dash_bootstrap_components as dbc
from dash import dcc, html

from fints_ledger.analyzer.data_access import AccountSummary, TransactionReader
from fints_ledger.analyzer.tables import (
    OPTIONAL_TXN_COLUMNS,
    build_transaction_columns,
    build_transaction_table_data,
    merge_txn_and_invest_rows,
    planned_invests_table,
    txn_table_conditional_style,
)
from fints_ledger.analyzer.tabs import (
    balance_tab_children,
    invests_tab_children,
    transactions_tab_children,
)

__all__ = [
    "OPTIONAL_TXN_COLUMNS",
    "account_dropdown_options",
    "build_layout",
    "build_transaction_columns",
    "build_transaction_table_data",
    "merge_txn_and_invest_rows",
    "parse_date_input",
    "planned_invests_table",
    "quick_range_dates",
    "txn_table_conditional_style",
]


def parse_date_input(value: Any) -> date | None:
    """Normalize Dash date props (often ``datetime`` from *DatePickerRange*) to ``date``."""
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if isinstance(value, str):
        s = value.strip()
        if not s:
            return None
        if "T" in s:
            return date.fromisoformat(s.split("T", 1)[0])
        return date.fromisoformat(s[:10])
    return None


def account_dropdown_options(
    summaries: list[AccountSummary], iban_labels: dict[str, str]
) -> tuple[list[dict[str, str]], str | None]:
    """Build ``(options, default_value)`` for the account ``dcc.Dropdown``."""
    options: list[dict[str, str]] = []
    for s in summaries:
        label = iban_labels.get(s.iban, s.iban)
        options.append({"label": f"{label} — {s.iban}", "value": s.iban})
    value = options[0]["value"] if options else None
    return options, value


def quick_range_dates(
    which: str, summaries: list[AccountSummary], iban: str | None
) -> tuple[date, date]:
    """Resolve 'week'/'month'/'year'/'all' to a (start_date, end_date) tuple."""
    today = date.today()
    if which == "week":
        return today - timedelta(days=7), today
    if which == "month":
        return today - timedelta(days=31), today
    if which == "year":
        return today - timedelta(days=365), today
    if iban:
        for s in summaries:
            if s.iban == iban and s.first_booking_date and s.last_booking_date:
                return s.first_booking_date, max(s.last_booking_date, today)
    return today - timedelta(days=90), today


def _no_database_banner(reader: TransactionReader) -> list[Any]:
    if reader.is_available():
        return []
    return [
        dbc.Alert(
            "Transaction database not found. Run a fetch first or check `archive.database` in config.yaml.",
            color="warning",
            className="mb-3 border-0 shadow-sm",
        )
    ]


def build_layout(
    reader: TransactionReader,
    iban_labels: dict[str, str],
) -> tuple[dbc.Container, list[AccountSummary]]:
    """Build the analyser's root layout. Returns ``(layout, summaries)``.

    The summaries list is returned so that callbacks can reuse it without
    hitting the DB again on every request.
    """
    summaries = reader.get_account_summaries()
    options, default_value = account_dropdown_options(summaries, iban_labels)

    today = date.today()
    default_start, default_end = today - timedelta(days=31), today

    layout = dbc.Container(
        fluid=True,
        className="app-shell py-4",
        children=[
            html.Header(
                [
                    html.H1(
                        "FinTS Ledger — Transaction Analyser",
                        className="app-title h3 mb-1",
                    ),
                    html.P(
                        "Account activity, balance, and planned investments.",
                        className="text-muted small mb-3",
                    ),
                ]
            ),
            html.Div(id="banner-no-db", children=_no_database_banner(reader)),
            _account_filter_card(options, default_value),
            _time_range_filter_card(default_start, default_end),
            _main_tabs(),
        ],
    )

    return layout, summaries


def _account_filter_card(
    options: list[dict[str, str]], default_value: str | None
) -> dbc.Card:
    return dbc.Card(
        className="account-filter-card mb-3 shadow-sm border-0",
        children=[
            dbc.CardBody(
                [
                    dbc.Label(
                        "Account",
                        className="filter-field-label fw-semibold small",
                    ),
                    dcc.Dropdown(
                        id="account-dd",
                        options=options,
                        value=default_value,
                        clearable=False,
                        searchable=False,
                        className="mt-1 filter-dd-account",
                        style={"maxWidth": "420px"},
                        persistence=True,
                        persistence_type="local",
                    ),
                ]
            ),
        ],
    )


def _time_range_filter_card(default_start: date, default_end: date) -> dbc.Card:
    quick_buttons = [
        ("Last week", "btn-rq-week"),
        ("Last month", "btn-rq-month"),
        ("Last year", "btn-rq-year"),
        ("All", "btn-rq-all"),
    ]
    return dbc.Card(
        className="time-range-filter-card toolbar-sticky mb-3 border-0 shadow-sm pill-toolbar",
        children=[
            dbc.CardBody(
                [
                    dbc.Label(
                        "Time range",
                        className="filter-field-label fw-semibold small d-block mb-2",
                    ),
                    html.Div(
                        className="d-flex flex-wrap gap-2 align-items-center",
                        children=[
                            dbc.ButtonGroup(
                                [
                                    dbc.Button(
                                        label,
                                        id=btn_id,
                                        n_clicks=0,
                                        outline=True,
                                        color="secondary",
                                        size="sm",
                                    )
                                    for label, btn_id in quick_buttons
                                ],
                                className="me-1",
                            ),
                            dcc.DatePickerRange(
                                id="date-range-main",
                                start_date=default_start.isoformat(),
                                end_date=default_end.isoformat(),
                                display_format="YYYY-MM-DD",
                                className="flex-grow-1 filter-dp-range",
                                style={"minWidth": "260px", "color": "#212529"},
                                persistence=True,
                                persistence_type="local",
                            ),
                        ],
                    ),
                ]
            ),
        ],
    )


def _main_tabs() -> dbc.Tabs:
    return dbc.Tabs(
        id="tabs-main",
        active_tab="tab-tx",
        persistence=True,
        persistence_type="local",
        className="mb-2",
        children=[
            dbc.Tab(
                transactions_tab_children(),
                label="Transactions",
                tab_id="tab-tx",
                tab_class_name="px-1",
            ),
            dbc.Tab(
                balance_tab_children(),
                label="Balance history",
                tab_id="tab-bal",
                tab_class_name="px-1",
            ),
            dbc.Tab(
                invests_tab_children(),
                label="Invests",
                tab_id="tab-inv",
                tab_class_name="px-1",
            ),
        ],
    )
