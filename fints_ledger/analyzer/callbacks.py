"""Callback registration for the Transaction Analyser.

:func:`register_callbacks` binds all Dash callbacks to a specific ``Dash``
app instance. Keeping registration app-scoped (instead of using the
module-level ``dash.callback`` decorator) makes it safe to create more than
one analyser app per process — useful in tests and during Gunicorn warmup.
"""

from __future__ import annotations

import logging
from datetime import date
from decimal import Decimal
from typing import Any

from dash import MATCH, Dash, Input, Output, State, callback_context, html, no_update
from dash.exceptions import PreventUpdate

from fints_ledger.analyzer.charts import build_balance_figure, empty_figure
from fints_ledger.analyzer.data_access import AccountSummary, TransactionReader
from fints_ledger.analyzer.invest_store import InvestStore
from fints_ledger.analyzer.layout import (
    parse_date_input,
    quick_range_dates,
)
from fints_ledger.analyzer.tables import (
    build_transaction_columns,
    build_transaction_table_data,
    merge_txn_and_invest_rows,
    planned_invests_table,
)

logger = logging.getLogger(__name__)


def register_callbacks(
    app: Dash,
    reader: TransactionReader,
    invest_store: InvestStore,
    summaries: list[AccountSummary],
) -> None:
    """Register every analyser callback against *app*.

    *reader*, *invest_store* and *summaries* are captured in the callback
    closures; they must remain valid for the lifetime of the Dash app.
    """

    @app.callback(
        Output("date-range-main", "start_date"),
        Output("date-range-main", "end_date"),
        Input("btn-rq-week", "n_clicks"),
        Input("btn-rq-month", "n_clicks"),
        Input("btn-rq-year", "n_clicks"),
        Input("btn-rq-all", "n_clicks"),
        State("account-dd", "value"),
        prevent_initial_call=True,
    )
    def apply_quick_range(_nw, _nm, _ny, _na, iban: str | None) -> tuple[str, str]:
        tid = callback_context.triggered_id
        key = "month"
        if tid == "btn-rq-week":
            key = "week"
        elif tid == "btn-rq-month":
            key = "month"
        elif tid == "btn-rq-year":
            key = "year"
        elif tid == "btn-rq-all":
            key = "all"
        start, end = quick_range_dates(key, summaries, iban)
        return start.isoformat(), end.isoformat()

    @app.callback(
        Output("table-transactions", "data"),
        Output("table-transactions", "columns"),
        Output("table-transactions", "sort_by"),
        Output("graph-balance", "figure"),
        Output("txn-table-summary", "children"),
        Input("account-dd", "value"),
        Input("date-range-main", "start_date"),
        Input("date-range-main", "end_date"),
        Input("column-visibility", "value"),
        Input("btn-invest-add", "n_clicks"),
        Input("invest-refresh", "data"),
    )
    def refresh_transactions_and_chart(
        iban: str | None,
        start: Any,
        end: Any,
        visible: list[str] | None,
        _na: int,
        _refresh: int,
    ) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]], Any, str]:
        default_sort = [{"column_id": "booking_date", "direction": "desc"}]
        if not iban:
            return (
                [],
                build_transaction_columns(visible),
                default_sort,
                empty_figure("Select an account."),
                "",
            )
        try:
            df = parse_date_input(start)
            dt = parse_date_input(end)
            merged = merge_txn_and_invest_rows(
                reader,
                invest_store,
                iban,
                df,
                dt,
                include_inactive_invests=True,
            )
            data = build_transaction_table_data(merged, visible)
            cols = build_transaction_columns(visible)
            anchor = reader.get_latest_anchor(iban)
            fig = build_balance_figure(reader, invest_store, iban, df, dt, anchor=anchor)
            summary_parts = [f"Showing {len(data)} row(s) (bookings and planned invests in range)."]
            if anchor is not None:
                summary_parts.append(
                    f"Last booked balance: {anchor.booked} {anchor.currency} "
                    f"(anchor {anchor.anchor_date.isoformat()}, source {anchor.source})."
                )
            else:
                summary_parts.append("No bank-supplied balance anchor yet – chart shows a relative balance.")
            return data, cols, default_sort, fig, " ".join(summary_parts)
        except Exception:
            logger.exception("Failed to refresh transactions table or balance chart.")
            return (
                [],
                build_transaction_columns(visible),
                default_sort,
                empty_figure("Error loading data — see server log for details."),
                "Error loading data — see server log.",
            )

    @app.callback(
        Output("table-invests-wrapper", "children"),
        Input("account-dd", "value"),
        Input("invest-refresh", "data"),
    )
    def refresh_invest_table(iban: str | None, _refresh: int) -> Any:
        if not iban:
            return html.P("Select an account.", className="text-muted small mb-0")
        rows = invest_store.list_for_account(iban, include_inactive=True)
        if not rows:
            return html.P("No planned invests for this account.", className="text-muted small mb-0")
        return planned_invests_table(rows)

    @app.callback(
        Output("invest-field-name", "value"),
        Output("invest-field-date", "date"),
        Output("invest-field-amount", "value"),
        Output("invest-field-active", "value"),
        Output("invest-edit-id", "data"),
        Input("account-dd", "value"),
    )
    def clear_invest_form_on_account_change(
        _iban: str | None,
    ) -> tuple[str, None, str, list[str], None]:
        return "", None, "", ["on"], None

    @app.callback(
        Output("invest-field-name", "value", allow_duplicate=True),
        Output("invest-field-date", "date", allow_duplicate=True),
        Output("invest-field-amount", "value", allow_duplicate=True),
        Output("invest-field-active", "value", allow_duplicate=True),
        Output("invest-edit-id", "data", allow_duplicate=True),
        Input({"type": "inv-edit", "index": MATCH}, "n_clicks"),
        State({"type": "inv-edit", "index": MATCH}, "id"),
        prevent_initial_call=True,
    )
    def load_invest_into_form(
        edit_clicks: int,
        id_obj: dict[str, Any],
    ) -> tuple[str, str | None, str | None, list[str], Any]:
        if not (edit_clicks or 0):
            raise PreventUpdate
        rid = int(id_obj["index"])
        inv = invest_store.get(rid)
        if not inv:
            return "", None, "", ["on"], None
        active_val = ["on"] if inv["active"] else []
        return (
            inv["name"],
            inv["date"],
            str(inv["amount"]),
            active_val,
            rid,
        )

    @app.callback(
        Output("invest-feedback", "children"),
        Output("invest-refresh", "data"),
        Output("invest-field-name", "value", allow_duplicate=True),
        Output("invest-field-date", "date", allow_duplicate=True),
        Output("invest-field-amount", "value", allow_duplicate=True),
        Output("invest-field-active", "value", allow_duplicate=True),
        Output("invest-edit-id", "data", allow_duplicate=True),
        Input("btn-invest-add", "n_clicks"),
        State("invest-edit-id", "data"),
        State("account-dd", "value"),
        State("invest-field-name", "value"),
        State("invest-field-date", "date"),
        State("invest-field-amount", "value"),
        State("invest-field-active", "value"),
        State("invest-refresh", "data"),
        prevent_initial_call=True,
    )
    def save_or_add_invest(
        _n_clicks: int,
        edit_id: int | None,
        iban: str | None,
        name: str | None,
        planned: str | None,
        amount_raw: str | None,
        active_vals: list[str] | None,
        refresh_n: int | None,
    ) -> Any:
        _nu = (no_update,) * 5
        if not iban:
            return ("Select an account first.", no_update, *_nu)
        if not name or not str(name).strip():
            return ("Name is required.", no_update, *_nu)
        if not planned:
            return ("Planned date is required.", no_update, *_nu)
        try:
            amt = Decimal(str(amount_raw or "0").replace(",", "."))
            if amt <= 0:
                return ("Amount must be greater than zero.", no_update, *_nu)
        except Exception:
            return ("Invalid amount.", no_update, *_nu)

        planned_d = date.fromisoformat(planned)
        active = bool(active_vals and "on" in active_vals)
        bump = (refresh_n or 0) + 1

        if edit_id is None:
            new_id = invest_store.create(
                name=str(name).strip(),
                planned_date=planned_d,
                amount=amt,
                currency="EUR",
                account_iban=iban,
                active=active,
            )
            return (
                f"Invest created (id {new_id}).",
                bump,
                "",
                None,
                "",
                ["on"],
                None,
            )
        invest_store.update(
            int(edit_id),
            name=str(name).strip(),
            planned_date=planned_d,
            amount=amt,
            active=active,
        )
        return (
            "Invest updated.",
            bump,
            no_update,
            no_update,
            no_update,
            no_update,
            no_update,
        )

    @app.callback(
        Output("invest-feedback", "children", allow_duplicate=True),
        Output("invest-refresh", "data", allow_duplicate=True),
        Output("invest-edit-id", "data", allow_duplicate=True),
        Input({"type": "inv-del", "index": MATCH}, "n_clicks"),
        State({"type": "inv-del", "index": MATCH}, "id"),
        State("invest-edit-id", "data"),
        State("invest-refresh", "data"),
        prevent_initial_call=True,
    )
    def delete_planned_invest_row(
        n_clicks: int,
        id_obj: dict[str, Any],
        edit_id: int | None,
        refresh_n: int | None,
    ) -> tuple[Any, Any, Any]:
        if not n_clicks:
            raise PreventUpdate
        rid = int(id_obj["index"])
        invest_store.delete(rid)
        new_refresh = (refresh_n or 0) + 1
        new_edit: Any = None if edit_id == rid else no_update
        return "Invest deleted.", new_refresh, new_edit

    @app.callback(
        Output("invest-feedback", "children", allow_duplicate=True),
        Output("invest-refresh", "data", allow_duplicate=True),
        Input({"type": "inv-active", "index": MATCH}, "value"),
        State({"type": "inv-active", "index": MATCH}, "id"),
        State("invest-refresh", "data"),
        prevent_initial_call=True,
    )
    def toggle_planned_invest_active(
        vals: list[str] | None,
        id_obj: dict[str, Any],
        refresh_n: int | None,
    ) -> tuple[str, int]:
        rid = int(id_obj["index"])
        active = bool(vals and "on" in vals)
        inv = invest_store.get(rid)
        if inv is None:
            raise PreventUpdate
        if bool(inv["active"]) == active:
            raise PreventUpdate
        invest_store.update(rid, active=active)
        return "Active updated.", (refresh_n or 0) + 1
