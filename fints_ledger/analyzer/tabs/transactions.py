"""Transactions tab: filters, table, export."""

from __future__ import annotations

from typing import Any

import dash_ag_grid as dag
import dash_bootstrap_components as dbc
import dash_mantine_components as dmc
from dash import dcc, html

from fints_ledger.analyzer.tables import (
    OPTIONAL_TXN_COLUMNS,
    build_transaction_columns,
)


def transactions_tab_children() -> list[Any]:
    """Transactions tab: export, search, type filter, column toggles, ag-grid."""
    return [
        html.Div(
            className="d-flex flex-wrap justify-content-between align-items-center gap-2 mb-2",
            children=[
                html.H2("Transactions", className="h5 mb-0"),
                dbc.Button(
                    [html.Span("📥 ", className="me-1"), "Export"],
                    id="btn-txn-export",
                    color="secondary",
                    size="sm",
                    outline=True,
                ),
            ],
        ),
        html.P(
            "Search and filter the merged view of bookings and planned invests. "
            "Use the global date range above.",
            className="text-muted small",
        ),
        dbc.Row(
            className="g-2 mb-2 align-items-end",
            children=[
                dbc.Col(
                    md=4,
                    children=[
                        dmc.TextInput(
                            id="txn-search",
                            label="Search",
                            placeholder="Purpose, counterparty, booking text…",
                            debounce=True,
                        ),
                    ],
                ),
                dbc.Col(
                    md=8,
                    children=[
                        dmc.RadioGroup(
                            id="txn-type-filter",
                            label="Row type",
                            value="all",
                            children=dmc.Group(
                                gap="md",
                                children=[
                                    dmc.Radio(label="All", value="all"),
                                    dmc.Radio(label="Transactions only", value="txn"),
                                    dmc.Radio(label="Planned invests only", value="inv"),
                                ],
                            ),
                        ),
                    ],
                ),
            ],
        ),
        dmc.CheckboxGroup(
            id="column-visibility",
            label="Optional columns",
            value=["purpose", "applicant_name"],
            children=dmc.Group(
                gap="sm",
                mt="xs",
                children=[
                    dmc.Checkbox(label=m["name"], value=m["key"])
                    for m in OPTIONAL_TXN_COLUMNS
                ],
            ),
            mb="md",
        ),
        dcc.Loading(
            id="loading-tx-table",
            type="circle",
            color="primary",
            className="mb-2",
            children=[
                dag.AgGrid(
                    id="table-transactions",
                    columnDefs=build_transaction_columns(["purpose", "applicant_name"]),
                    rowData=[],
                    defaultColDef={
                        "sortable": True,
                        "resizable": True,
                        "filter": True,
                        "minWidth": 80,
                    },
                    dashGridOptions={
                        # Opt into legacy CSS theming so the className-driven
                        # light/dark switch (ag-theme-quartz / -dark) is honoured.
                        "theme": "legacy",
                        "pagination": True,
                        "paginationPageSize": 25,
                        "paginationPageSizeSelector": [10, 25, 50, 100],
                        "animateRows": False,
                        "rowSelection": "single",
                        "domLayout": "normal",
                        "tooltipShowDelay": 300,
                    },
                    className="ag-theme-quartz",
                    style={"height": "480px", "minHeight": "380px"},
                ),
            ],
        ),
        html.P(
            id="txn-table-summary",
            children="",
            className="text-muted small mt-2 mb-0",
        ),
        dcc.Download(id="download-txn-csv"),
    ]
