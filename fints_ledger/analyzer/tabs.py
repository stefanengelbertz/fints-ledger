"""Per-tab content builders for the analyser UI."""

from __future__ import annotations

from typing import Any

from dash import dcc, html
from dash.dash_table import DataTable

from fints_ledger.analyzer.forms import planned_invests_form
from fints_ledger.analyzer.tables import (
    OPTIONAL_TXN_COLUMNS,
    build_transaction_columns,
    txn_table_conditional_style,
)


def transactions_tab_children() -> list[Any]:
    """Content of the *Transactions* tab (checklist + DataTable + summary)."""
    return [
        html.H4("Transactions & planned invests", className="h5 mb-2"),
        html.P(
            "Toggle optional columns. Planned invests appear as separate rows.",
            className="text-muted small",
        ),
        dcc.Checklist(
            id="column-visibility",
            options=[{"label": m["name"], "value": m["key"]} for m in OPTIONAL_TXN_COLUMNS],
            value=["purpose", "applicant_name"],
            inline=True,
            className="mb-3",
            inputClassName="form-check-input me-1",
            labelClassName="form-check-label me-3",
            persistence=True,
            persistence_type="local",
        ),
        dcc.Loading(
            id="loading-tx-table",
            type="circle",
            color="primary",
            className="mb-2",
            children=[
                html.Div(
                    className="txn-data-table",
                    children=[
                        DataTable(
                            id="table-transactions",
                            columns=build_transaction_columns(["purpose", "applicant_name"]),
                            data=[],
                            page_size=25,
                            sort_action="native",
                            sort_by=[{"column_id": "booking_date", "direction": "desc"}],
                            fixed_rows={"headers": True},
                            style_table={
                                "overflowX": "auto",
                                "overflowY": "auto",
                                "maxHeight": "480px",
                                "minHeight": "120px",
                            },
                            style_cell={
                                "textAlign": "left",
                                "padding": "8px",
                                "fontFamily": "inherit",
                            },
                            style_cell_conditional=[
                                {
                                    "if": {"column_id": "amount"},
                                    "textAlign": "right",
                                    "fontVariantNumeric": "tabular-nums",
                                },
                            ],
                            style_header={
                                "fontWeight": "600",
                                "backgroundColor": "#e9ecef",
                                "color": "#212529",
                            },
                            style_data_conditional=txn_table_conditional_style(),
                        ),
                    ],
                ),
            ],
        ),
        html.P(
            id="txn-table-summary",
            children="",
            className="text-muted small mt-2 mb-0",
        ),
    ]


def balance_tab_children() -> list[Any]:
    """Content of the *Balance history* tab."""
    return [
        html.H4("Balance history", className="h5 mb-2"),
        html.P(
            "Solid line: booked transactions only. Dashed line: includes active planned "
            "invests as outflows on their planned dates.",
            className="text-muted small",
        ),
        dcc.Loading(
            id="loading-balance-chart",
            type="circle",
            color="primary",
            children=[dcc.Graph(id="graph-balance", className="dash-graph")],
        ),
    ]


def invests_tab_children() -> list[Any]:
    """Content of the *Invests* tab (current list + Add/edit form)."""
    return [
        html.H4("Planned invests", className="h5 mb-2"),
        html.P(
            "Add or edit planned investments below; use the row actions. "
            "Amounts reduce the projected balance on the planned date.",
            className="text-muted small",
        ),
        dcc.Store(id="invest-refresh", data=0),
        html.Div(id="table-invests-wrapper", className="mb-3"),
        planned_invests_form(),
    ]
