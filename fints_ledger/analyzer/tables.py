"""Table-oriented helpers for the analyser UI.

This module owns the ``DataTable`` column spec, row-flattening, conditional
styling, and the HTML table that renders the list of planned invests with
per-row edit/delete actions.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Any

import dash_bootstrap_components as dbc
from dash import dcc, html
from dash.dash_table.Format import Format, Group, Scheme
from dash_iconify import DashIconify

from fints_ledger.analyzer.data_access import TransactionReader
from fints_ledger.analyzer.invest_store import InvestStore

# Columns the user can toggle on the Transactions tab.
OPTIONAL_TXN_COLUMNS: list[dict[str, str]] = [
    {"key": "purpose", "name": "Purpose"},
    {"key": "booking_text", "name": "Booking text"},
    {"key": "applicant_name", "name": "Counterparty"},
    {"key": "applicant_iban", "name": "Counterparty IBAN"},
    {"key": "value_date", "name": "Value date"},
    {"key": "end_to_end_ref", "name": "End-to-end ref"},
]


def txn_table_conditional_style() -> list[dict[str, Any]]:
    """Explicit hex colors — CSS variables are unreliable inside DataTable inline styles.

    Amount colors chosen for acceptable contrast on both light and dark row backgrounds
    (dark mode row bg is overridden via app.css + data-bs-theme).
    """
    return [
        {"if": {"row_index": "even"}, "backgroundColor": "#ffffff"},
        {"if": {"row_index": "odd"}, "backgroundColor": "#f3f4f6"},
        {"if": {"column_id": "amount", "filter_query": "{amount} < 0"}, "color": "#e03131"},
        {"if": {"column_id": "amount", "filter_query": "{amount} > 0"}, "color": "#2b8a3e"},
    ]


def build_transaction_columns(visible_optional: list[str] | None) -> list[dict[str, Any]]:
    """Build the DataTable columns spec given which optional columns are visible."""
    vis = set(visible_optional or [])
    cols: list[dict[str, Any]] = [
        {"name": "Date", "id": "booking_date"},
        {"name": "Type", "id": "entry_type"},
        {
            "name": "Amount",
            "id": "amount",
            "type": "numeric",
            "format": Format(precision=2, scheme=Scheme.fixed, group=Group.yes),
        },
        {"name": "CCY", "id": "currency"},
    ]
    for meta in OPTIONAL_TXN_COLUMNS:
        if meta["key"] in vis:
            cols.append({"name": meta["name"], "id": meta["key"]})
    return cols


def build_transaction_table_data(
    merged_rows: list[dict[str, Any]], visible_optional: list[str] | None
) -> list[dict[str, Any]]:
    """Flatten merged transaction rows for DataTable ``data`` prop."""
    vis = set(visible_optional or [])
    out: list[dict[str, Any]] = []
    for r in merged_rows:
        row: dict[str, Any] = {
            "booking_date": r["booking_date"],
            "entry_type": r["entry_type"],
            "amount": float(Decimal(r["amount"])),
            "currency": r["currency"],
        }
        for meta in OPTIONAL_TXN_COLUMNS:
            if meta["key"] in vis:
                row[meta["key"]] = r.get(meta["key"], "")
        out.append(row)
    return out


def merge_txn_and_invest_rows(
    reader: TransactionReader,
    invest_store: InvestStore,
    iban: str,
    date_from: date | None,
    date_to: date | None,
    *,
    include_inactive_invests: bool = False,
) -> list[dict[str, Any]]:
    """Merge archived transactions with planned invests (as negative rows), sorted by date."""
    tx_rows = reader.get_transactions(iban, date_from, date_to)
    inv_rows = invest_store.list_for_account(
        iban,
        include_inactive=include_inactive_invests,
        date_from=date_from,
        date_to=date_to,
    )
    merged: list[dict[str, Any]] = []
    for t in tx_rows:
        merged.append(
            {
                "row_kind": "transaction",
                "booking_date": t["booking_date"],
                "value_date": t["value_date"] or "",
                "amount": t["amount"],
                "currency": t["currency"] or "EUR",
                "entry_type": "Transaction",
                "name": (t["applicant_name"] or "").strip() or "—",
                "purpose": t["purpose"] or "",
                "booking_text": t["booking_text"] or "",
                "applicant_name": t["applicant_name"] or "",
                "applicant_iban": t["applicant_iban"] or "",
                "end_to_end_ref": t["end_to_end_ref"] or "",
            }
        )
    for inv in inv_rows:
        status = "Active" if inv["active"] else "Inactive"
        merged.append(
            {
                "row_kind": "invest",
                "booking_date": inv["date"],
                "value_date": "",
                "amount": str(-Decimal(inv["amount"])),
                "currency": inv["currency"] or "EUR",
                "entry_type": f"Planned invest ({status})",
                "name": inv["name"],
                "purpose": "—",
                "booking_text": "",
                "applicant_name": inv["name"],
                "applicant_iban": "",
                "end_to_end_ref": "",
            }
        )
    merged.sort(
        key=lambda r: (
            r["booking_date"],
            0 if r["row_kind"] == "transaction" else 1,
        ),
        reverse=True,
    )
    return merged


def planned_invests_table(rows: list[dict[str, Any]]) -> html.Table:
    """HTML table with per-row Active checkbox, Edit (load form), and Del."""
    header = html.Tr(
        [
            html.Th("ID"),
            html.Th("Name"),
            html.Th("Date"),
            html.Th("Amount"),
            html.Th("CCY"),
            html.Th("Active"),
            html.Th(""),
            html.Th(""),
        ]
    )
    body: list[html.Tr] = []
    for r in rows:
        rid = int(r["id"])
        is_active = bool(r.get("active"))
        body.append(
            html.Tr(
                [
                    html.Td(str(rid)),
                    html.Td(r["name"]),
                    html.Td(r["date"]),
                    html.Td(r["amount"]),
                    html.Td(r.get("currency") or "EUR"),
                    html.Td(
                        className="inv-active-cell",
                        children=[
                            html.Div(
                                className="inv-active-check-compact",
                                children=[
                                    dcc.Checklist(
                                        id={"type": "inv-active", "index": rid},
                                        options=[{"label": "", "value": "on"}],
                                        value=["on"] if is_active else [],
                                        className="mb-0 inv-active-checklist",
                                        inputClassName="form-check-input m-0",
                                    )
                                ],
                            )
                        ],
                    ),
                    html.Td(
                        dbc.Button(
                            DashIconify(icon="mdi:pencil-outline", width=20),
                            id={"type": "inv-edit", "index": rid},
                            n_clicks=0,
                            color="primary",
                            outline=True,
                            size="sm",
                            title="Edit",
                            className="inv-icon-btn",
                        )
                    ),
                    html.Td(
                        dbc.Button(
                            DashIconify(icon="mdi:delete-outline", width=20),
                            id={"type": "inv-del", "index": rid},
                            n_clicks=0,
                            color="danger",
                            outline=True,
                            size="sm",
                            title="Delete",
                            className="inv-icon-btn",
                        )
                    ),
                ]
            )
        )
    return html.Table([header] + body, className="table-invest")
