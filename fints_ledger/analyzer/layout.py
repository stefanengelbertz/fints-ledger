"""Layout shell for the Transaction Analyser.

This module orchestrates the top-level page layout: header, filter cards,
and the tabbed content area. UI sub-modules handle the details:

* :mod:`fints_ledger.analyzer.tables` — ag-grid column definitions,
  row-flattening, and the planned-invests HTML table.
* :mod:`fints_ledger.analyzer.forms` — planned-invests add/edit form.
* :mod:`fints_ledger.analyzer.tabs` — per-tab content builders.

Small helpers used by callbacks (``parse_date_input``,
``account_dropdown_options``, ``quick_range_dates``, ``account_date_bounds``)
also live here.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Any

import dash_bootstrap_components as dbc
import dash_mantine_components as dmc
from dash import dcc, html

from fints_ledger.analyzer.data_access import AccountSummary, TransactionReader
from fints_ledger.analyzer.header import top_app_bar
from fints_ledger.analyzer.invest_store import InvestStore
from fints_ledger.analyzer.settings import settings_tab_children
from fints_ledger.analyzer.sidebar import icon_sidebar
from fints_ledger.analyzer.tabs import (
    balance_tab_children,
    invests_tab_children,
    transactions_tab_children,
)
from fints_ledger.analyzer.unlock_modal import unlock_modal
from fints_ledger.app_state import AppState

__all__ = [
    "account_dropdown_options",
    "build_layout",
    "parse_date_input",
    "quick_range_dates",
    "unpack_date_range",
]


def parse_date_input(value: Any) -> date | None:
    """Normalize Dash date props (string / ``datetime`` / ``date``) to ``date``."""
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


def unpack_date_range(value: Any) -> tuple[date | None, date | None]:
    """Normalise ``dmc.DatePickerInput`` (type=range) ``value`` to ``(start, end)``.

    The component delivers either ``None``, ``[start, end]``, or ``(start, end)``,
    where each element can be a date string, ``datetime``, ``date``, or ``None``.
    Returns ``(None, None)`` when the input does not contain two date-like items.
    """
    if value is None:
        return None, None
    if isinstance(value, (list, tuple)):
        if len(value) < 2:
            return None, None
        start = parse_date_input(value[0])
        end = parse_date_input(value[1])
        return start, end
    # Be tolerant: a single date treats it as a single-day range (debugging aid).
    single = parse_date_input(value)
    return single, single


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
    which: str,
    summaries: list[AccountSummary],
    iban: str | None,
    invest_store: InvestStore | None = None,
) -> tuple[date, date]:
    """Resolve 'week'/'month'/'year'/'all' to a (start_date, end_date) tuple."""
    today = date.today()
    if which == "week":
        return today - timedelta(days=7), today
    if which == "month":
        return today - timedelta(days=31), today
    if which == "year":
        return today - timedelta(days=365), today
    if which == "all" and iban:
        candidates: list[date] = [today]
        for s in summaries:
            if s.iban != iban:
                continue
            if s.first_booking_date:
                candidates.append(s.first_booking_date)
            if s.last_booking_date:
                candidates.append(s.last_booking_date)
            if s.first_anchor_date:
                candidates.append(s.first_anchor_date)
            if s.last_anchor_date:
                candidates.append(s.last_anchor_date)
        if invest_store is not None:
            for inv in invest_store.list_for_account(iban, include_inactive=False):
                candidates.append(date.fromisoformat(inv["date"]))
        if len(candidates) > 1:
            return min(candidates), max(candidates)
    if iban:
        for s in summaries:
            if s.iban == iban and s.first_booking_date and s.last_booking_date:
                return s.first_booking_date, max(s.last_booking_date, today)
    return today - timedelta(days=90), today


def account_date_bounds(
    reader: TransactionReader,
    invest_store: InvestStore,
    summaries: list[AccountSummary],
    iban: str | None,
) -> tuple[date | None, date | None]:
    """Union of transaction, anchor, and *active* planned-invest dates for the date picker."""
    del reader  # currently unused — kept for symmetry with the AccountSummary source.
    if not iban:
        return None, None
    today = date.today()
    candidates: list[date] = [today]
    for s in summaries:
        if s.iban != iban:
            continue
        if s.first_booking_date:
            candidates.append(s.first_booking_date)
        if s.last_booking_date:
            candidates.append(s.last_booking_date)
        if s.first_anchor_date:
            candidates.append(s.first_anchor_date)
        if s.last_anchor_date:
            candidates.append(s.last_anchor_date)
    for inv in invest_store.list_for_account(iban, include_inactive=False):
        candidates.append(date.fromisoformat(inv["date"]))
    if len(candidates) <= 1:
        return None, None
    return min(candidates), max(candidates)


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
    invest_store: InvestStore,
    iban_labels: dict[str, str],
    state: AppState,
) -> tuple[dbc.Container, list[AccountSummary]]:
    """Build the analyser's root layout. Returns ``(layout, summaries)``.

    The summaries list is returned so that callbacks can reuse it without
    hitting the DB again on every request.
    """
    summaries = reader.get_account_summaries()
    options, default_value = account_dropdown_options(summaries, iban_labels)

    today = date.today()
    default_start, default_end = today - timedelta(days=31), today

    initial_yaml = ""
    try:
        if state.config_path.is_file():
            initial_yaml = state.config_path.read_text(encoding="utf-8")
    except OSError:
        initial_yaml = ""

    unlocked = state.is_unlocked()
    min_b, max_b = account_date_bounds(reader, invest_store, summaries, default_value)

    layout = dbc.Container(
        fluid=True,
        className="app-shell py-3",
        children=[
            top_app_bar(options, default_value, unlocked=unlocked),
            html.Div(id="banner-no-db", children=_no_database_banner(reader)),
            dbc.Row(
                className="g-3 analyzer-shell-row align-items-stretch flex-md-nowrap",
                children=[
                    dbc.Col(
                        width=12,
                        md="auto",
                        className="analyzer-sidebar-col d-flex col-12 col-md-auto",
                        children=icon_sidebar(),
                    ),
                    dbc.Col(
                        className="analyzer-main-col col-12 col-md min-w-0",
                        children=[
                            _time_range_filter_card(default_start, default_end, min_b, max_b),
                            _main_tabs(initial_yaml, state),
                        ],
                    ),
                ],
            ),
            unlock_modal(),
            dcc.Store(id="settings-yaml-snapshot", data=initial_yaml),
        ],
    )

    return layout, summaries


def _time_range_filter_card(
    default_start: date,
    default_end: date,
    min_d: date | None,
    max_d: date | None,
) -> dbc.Card:
    quick_buttons = [
        ("Last week", "btn-rq-week"),
        ("Last month", "btn-rq-month"),
        ("Last year", "btn-rq-year"),
        ("All", "btn-rq-all"),
    ]
    dp_extra: dict[str, Any] = {
        "id": "date-range-main",
        "type": "range",
        "value": [default_start.isoformat(), default_end.isoformat()],
        "valueFormat": "YYYY-MM-DD",
        "clearable": False,
        "placeholder": "YYYY-MM-DD – YYYY-MM-DD",
        "className": "flex-grow-1 filter-dp-range",
        "style": {"minWidth": "260px"},
        "persistence": True,
        "persistence_type": "local",
    }
    if min_d is not None:
        dp_extra["minDate"] = min_d.isoformat()
    if max_d is not None:
        dp_extra["maxDate"] = max_d.isoformat()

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
                        className="d-flex flex-wrap flex-md-nowrap gap-2 align-items-center time-range-inner",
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
                            dmc.DatePickerInput(**dp_extra),
                        ],
                    ),
                ]
            ),
        ],
    )


def _main_tabs(initial_yaml: str, state: AppState) -> dbc.Tabs:
    return dbc.Tabs(
        id="tabs-main",
        active_tab="tab-tx",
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
            dbc.Tab(
                settings_tab_children(state=state, initial_yaml=initial_yaml),
                label="Settings",
                tab_id="tab-set",
                tab_class_name="px-1",
            ),
        ],
    )
