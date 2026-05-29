"""Callback registration for the Transaction Analyser.

:func:`register_callbacks` binds all Dash callbacks to a specific ``Dash``
app instance. Keeping registration app-scoped (instead of using the
module-level ``dash.callback`` decorator) makes it safe to create more than
one analyser app per process — useful in tests and during Gunicorn warmup.
"""

from __future__ import annotations

import base64
import csv
import logging
import tempfile
from datetime import date
from decimal import Decimal
from io import StringIO
from pathlib import Path
from typing import Any

import dash_bootstrap_components as dbc
from dash import MATCH, Dash, Input, Output, State, callback_context, html, no_update
from dash.exceptions import PreventUpdate

from fints_ledger.analyzer.charts import build_balance_figure, empty_figure
from fints_ledger.analyzer.data_access import AccountSummary, TransactionReader
from fints_ledger.analyzer.invest_store import InvestStore
from fints_ledger.analyzer.layout import (
    account_date_bounds,
    quick_range_dates,
    unpack_date_range,
)
from fints_ledger.analyzer.settings import build_settings_panel
from fints_ledger.analyzer.settings_callbacks import register_settings_callbacks
from fints_ledger.analyzer.tables import (
    build_transaction_columns,
    build_transaction_table_data,
    merge_txn_and_invest_rows,
    planned_invests_table,
)
from fints_ledger.app_state import AppState
from fints_ledger.config import load_config
from fints_ledger.credential_store import load_credentials

logger = logging.getLogger(__name__)


def _filter_txn_rows(
    merged: list[dict[str, Any]],
    search_q: str | None,
    type_filter: str | None,
) -> list[dict[str, Any]]:
    q = (search_q or "").strip().lower()
    tf = (type_filter or "all").strip().lower()
    out: list[dict[str, Any]] = []
    for r in merged:
        if tf == "txn" and r.get("row_kind") != "transaction":
            continue
        if tf == "inv" and r.get("row_kind") != "invest":
            continue
        if q:
            blob = " ".join(
                str(r.get(k) or "").lower()
                for k in ("purpose", "applicant_name", "booking_text", "name", "entry_type")
            )
            if q not in blob:
                continue
        out.append(r)
    return out


def register_callbacks(
    app: Dash,
    reader: TransactionReader,
    invest_store: InvestStore,
    summaries: list[AccountSummary],
    state: AppState,
) -> None:
    """Register every analyser callback against *app*.

    *reader*, *invest_store* and *summaries* are captured in the callback
    closures; they must remain valid for the lifetime of the Dash app.
    """
    register_settings_callbacks(app, state)

    @app.callback(
        Output("date-range-main", "value"),
        Input("btn-rq-week", "n_clicks"),
        Input("btn-rq-month", "n_clicks"),
        Input("btn-rq-year", "n_clicks"),
        Input("btn-rq-all", "n_clicks"),
        State("account-dd", "value"),
        prevent_initial_call=True,
    )
    def apply_quick_range(_nw, _nm, _ny, _na, iban: str | None) -> list[str]:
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
        start, end = quick_range_dates(key, summaries, iban, invest_store=invest_store)
        return [start.isoformat(), end.isoformat()]

    @app.callback(
        Output("table-transactions", "rowData"),
        Output("table-transactions", "columnDefs"),
        Output("graph-balance", "figure"),
        Output("txn-table-summary", "children"),
        Input("account-dd", "value"),
        Input("date-range-main", "value"),
        Input("column-visibility", "value"),
        Input("btn-invest-add", "n_clicks"),
        Input("invest-refresh", "data"),
        Input("txn-search", "value"),
        Input("txn-type-filter", "value"),
        Input("ui-reload-tick", "data"),
        Input("active-theme", "data"),
    )
    def refresh_transactions_and_chart(
        iban: str | None,
        date_value: Any,
        visible: list[str] | None,
        _na: int,
        _refresh: int,
        search_q: str | None,
        type_filter: str | None,
        _tick: int,
        theme: str | None,
    ) -> tuple[list[dict[str, Any]], list[dict[str, Any]], Any, str]:
        active_theme = theme if theme in ("light", "dark") else "light"
        if not iban:
            return (
                [],
                build_transaction_columns(visible),
                empty_figure("Select an account.", theme=active_theme),
                "",
            )
        try:
            df, dt = unpack_date_range(date_value)
            merged = merge_txn_and_invest_rows(
                reader,
                invest_store,
                iban,
                df,
                dt,
                include_inactive_invests=True,
            )
            merged = _filter_txn_rows(merged, search_q, type_filter)
            data = build_transaction_table_data(merged, visible)
            cols = build_transaction_columns(visible)
            anchor = reader.get_latest_anchor(iban)
            fig = build_balance_figure(reader, invest_store, iban, df, dt, theme=active_theme)
            summary_parts = [f"Showing {len(data)} row(s) after filters."]
            if anchor is not None:
                summary_parts.append(
                    f"Latest anchor: {anchor.booked} {anchor.currency} on {anchor.anchor_date.isoformat()} "
                    f"({anchor.source})."
                )
            else:
                summary_parts.append("No bank balance anchors yet — chart needs at least one anchor.")
            return data, cols, fig, " ".join(summary_parts)
        except Exception:
            logger.exception("Failed to refresh transactions table or balance chart.")
            return (
                [],
                build_transaction_columns(visible),
                empty_figure(
                    "Error loading data — see server log for details.",
                    theme=active_theme,
                ),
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

    @app.callback(
        Output("tabs-main", "active_tab"),
        Input("sidebar-tab-tx", "n_clicks"),
        Input("sidebar-tab-bal", "n_clicks"),
        Input("sidebar-tab-inv", "n_clicks"),
        Input("sidebar-tab-set", "n_clicks"),
        prevent_initial_call=True,
    )
    def sidebar_switch_tab(_tx, _bal, _inv, _st) -> str:
        tid = callback_context.triggered_id
        mapping = {
            "sidebar-tab-tx": "tab-tx",
            "sidebar-tab-bal": "tab-bal",
            "sidebar-tab-inv": "tab-inv",
            "sidebar-tab-set": "tab-set",
        }
        return mapping.get(str(tid), "tab-tx")

    @app.callback(
        Output("settings-message", "children"),
        Output("settings-yaml-snapshot", "data", allow_duplicate=True),
        Input("btn-yaml-save", "n_clicks"),
        State("settings-yaml-editor", "value"),
        prevent_initial_call=True,
    )
    def settings_yaml_save(_ns: int, yaml_text: str | None) -> tuple[str, Any]:
        if yaml_text is None:
            return "Empty editor.", no_update
        tmp_dir = Path(tempfile.mkdtemp())
        tmp = tmp_dir / "cfg.yaml"
        try:
            tmp.write_text(str(yaml_text), encoding="utf-8")
            new_cfg = load_config(tmp)
        except Exception as exc:
            return f"Save rejected: {exc}", no_update
        finally:
            try:
                tmp.unlink(missing_ok=True)
                tmp_dir.rmdir()
            except OSError:
                pass
        state.save_cfg(new_cfg)
        sched = state.scheduler
        if sched is not None:
            try:
                sched.reschedule()
            except Exception:
                logger.debug("reschedule after yaml save", exc_info=True)
        return "Configuration saved.", str(yaml_text)

    @app.callback(
        Output("unlock-modal", "is_open"),
        Input("btn-open-unlock-modal", "n_clicks"),
        Input("btn-unlock-cancel", "n_clicks"),
        State("unlock-modal", "is_open"),
        prevent_initial_call=True,
    )
    def toggle_unlock_modal(open_clicks: int, cancel_clicks: int, is_open: bool) -> bool:
        tid = callback_context.triggered_id
        if tid == "btn-unlock-cancel":
            return False
        if tid == "btn-open-unlock-modal":
            return True
        raise PreventUpdate

    @app.callback(
        Output("header-lock-slot", "children"),
        Output("unlock-modal", "is_open", allow_duplicate=True),
        Output("settings-message", "children", allow_duplicate=True),
        Input("btn-unlock-modal-submit", "n_clicks"),
        State("unlock-modal-password", "value"),
        prevent_initial_call=True,
    )
    def unlock_from_modal(_n: int, password: str | None) -> tuple[Any, bool, str]:
        if not password or not str(password).strip():
            return no_update, True, "Enter a master password."
        try:
            load_credentials(state.cfg.credential_file, master_key=str(password).strip())
        except Exception as exc:
            return no_update, True, f"Unlock failed: {exc}"
        state.set_master_key(str(password).strip())
        sched = state.scheduler
        if sched is not None:
            try:
                sched.reschedule()
            except Exception:
                logger.debug("reschedule after unlock", exc_info=True)
        badge = dbc.Badge("Unlocked", color="success", className="px-2 py-2")
        return badge, False, "Unlocked successfully."

    @app.callback(
        Output("settings-panel-outlet", "children"),
        Input("settings-section", "value"),
        Input("ui-reload-tick", "data"),
        State("settings-yaml-snapshot", "data"),
    )
    def settings_panel_routing(
        section: str | None, _tick: int, yaml_snap: str | None
    ) -> list[Any]:
        sec = section or "bank"
        return build_settings_panel(sec, state=state, initial_yaml=str(yaml_snap or ""))

    @app.callback(
        Output("date-range-main", "minDate"),
        Output("date-range-main", "maxDate"),
        Input("account-dd", "value"),
    )
    def update_datepicker_bounds(iban: str | None) -> tuple[Any, Any]:
        lo, hi = account_date_bounds(reader, invest_store, summaries, iban)
        if lo is None:
            return None, None
        return lo.isoformat(), hi.isoformat() if hi else None

    @app.callback(
        Output("settings-last-fetch", "children"),
        Input("header-status-interval", "n_intervals"),
        Input("account-dd", "value"),
        Input("ui-reload-tick", "data"),
        Input("btn-fetch-now", "n_clicks"),
    )
    def settings_last_fetch_line(_iv: int, _iban: str | None, _tick: int, _fc: int | None) -> str:
        row = reader.get_latest_fetch_log()
        if not row or not row.get("fetch_date"):
            return "Last fetch: (none logged yet)"
        st = row.get("status", "?")
        fd = row.get("fetch_date")
        return f"Last fetch: {st} @ {fd}"

    @app.callback(
        Output("header-status-strip", "children"),
        Input("header-status-interval", "n_intervals"),
        Input("account-dd", "value"),
        Input("ui-reload-tick", "data"),
    )
    def header_status_strip(_iv: int, iban: str | None, _tick: int) -> str:
        parts: list[str] = []
        if iban:
            n = reader.count_anchors(iban)
            parts.append(f"◐ {n} anchor(s)")
        row = reader.get_latest_fetch_log()
        if row and row.get("fetch_date"):
            parts.append(f"Last sync row: {row.get('status', '?')} @ {row.get('fetch_date')}")
        else:
            parts.append("No fetch log yet")
        if state.cfg.sync.enabled:
            parts.append(f"Scheduler: every {state.cfg.sync.interval_minutes} min")
        else:
            parts.append("Scheduler: off")
        return " · ".join(parts)

    @app.callback(
        Output("ui-reload-tick", "data"),
        Input("btn-data-reload", "n_clicks"),
        State("ui-reload-tick", "data"),
        prevent_initial_call=True,
    )
    def bump_ui_reload(_n: int, tick: int | None) -> int:
        return int(tick or 0) + 1

    app.clientside_callback(
        """
        function(n) {
            var el = document.documentElement;
            var current = el.getAttribute("data-bs-theme") || "light";
            var next = current;
            if (n) {
                next = (current === "dark") ? "light" : "dark";
                el.setAttribute("data-bs-theme", next);
                try {
                    localStorage.setItem("fints-ledger-bs-theme", next);
                } catch (_e) { /* private mode etc. */ }
                if (window.FintsLedgerTheme && typeof window.FintsLedgerTheme.set === "function") {
                    window.FintsLedgerTheme.set(next);
                }
            }
            return [next, (n || 0)];
        }
        """,
        [Output("active-theme", "data"), Output("theme-ui-ack", "data")],
        Input("btn-theme-toggle", "n_clicks"),
    )

    app.clientside_callback(
        """
        function(_n) {
            var stored = null;
            try {
                stored = localStorage.getItem("fints-ledger-bs-theme");
            } catch (_e) { stored = null; }
            var theme = (stored === "dark" || stored === "light")
                ? stored
                : (document.documentElement.getAttribute("data-bs-theme") || "light");
            document.documentElement.setAttribute("data-bs-theme", theme);
            return theme;
        }
        """,
        Output("active-theme", "data", allow_duplicate=True),
        Input("active-theme", "data"),
        prevent_initial_call="initial_duplicate",
    )

    app.clientside_callback(
        """
        function(theme) {
            return (theme === "dark") ? "ag-theme-quartz-dark" : "ag-theme-quartz";
        }
        """,
        Output("table-transactions", "className"),
        Input("active-theme", "data"),
    )

    app.clientside_callback(
        """
        function(theme) {
            return (theme === "dark") ? "dark" : "light";
        }
        """,
        Output("mantine-provider", "forceColorScheme"),
        Input("active-theme", "data"),
    )

    @app.callback(
        Output("download-txn-csv", "data"),
        Input("btn-txn-export", "n_clicks"),
        State("account-dd", "value"),
        State("date-range-main", "value"),
        State("column-visibility", "value"),
        State("txn-search", "value"),
        State("txn-type-filter", "value"),
        prevent_initial_call=True,
    )
    def export_transactions_csv(
        _n: int,
        iban: str | None,
        date_value: Any,
        visible: list[str] | None,
        search_q: str | None,
        type_filter: str | None,
    ) -> dict[str, Any] | None:
        if not iban:
            return None
        df, dt = unpack_date_range(date_value)
        merged = merge_txn_and_invest_rows(
            reader, invest_store, iban, df, dt, include_inactive_invests=True
        )
        merged = _filter_txn_rows(merged, search_q, type_filter)
        buf = StringIO()
        w = csv.writer(buf)
        w.writerow(
            ["booking_date", "entry_type", "amount", "currency", "purpose", "applicant_name", "booking_text"]
        )
        for r in merged:
            w.writerow(
                [
                    r.get("booking_date"),
                    r.get("entry_type"),
                    r.get("amount"),
                    r.get("currency"),
                    r.get("purpose", ""),
                    r.get("applicant_name", ""),
                    r.get("booking_text", ""),
                ]
            )
        raw = buf.getvalue().encode("utf-8")
        return {
            "content": base64.b64encode(raw).decode("ascii"),
            "filename": f"transactions-{iban}-{date.today().isoformat()}.csv",
            "type": "text/csv",
            "base64": True,
        }

    @app.callback(
        Output("settings-yaml-editor", "value"),
        Input("btn-yaml-reload", "n_clicks"),
        prevent_initial_call=True,
    )
    def settings_yaml_reload(_n: int) -> str:
        try:
            return state.config_path.read_text(encoding="utf-8")
        except OSError as exc:
            return f"# Failed to read config: {exc}"

    @app.callback(
        Output("fetch-now-hint", "children"),
        Input("btn-fetch-now", "n_clicks"),
        prevent_initial_call=True,
    )
    def settings_fetch_now(_n: int) -> str:
        if not state.is_unlocked():
            return "Unlock credentials first."
        sched = state.scheduler
        if sched is None:
            return "Scheduler not available in this process."
        return (
            "Fetch finished."
            if sched.trigger_now()
            else "Fetch already running — try again in a moment."
        )
