"""Dash wiring for the Settings tab save buttons.

Every callback in this module is a thin adapter that pulls form values from
:class:`dash.State`, delegates to the pure helpers in
:mod:`fints_ledger.analyzer.settings_actions`, and pushes the result into
the per-section feedback line + the global ``settings-message`` strip.
After a successful save the ``ui-reload-tick`` store is bumped so
:func:`settings_panel_routing` re-renders with the fresh values.
"""

from __future__ import annotations

import logging
from typing import Any

from dash import ALL, Dash, Input, Output, State, callback_context, no_update
from dash.exceptions import PreventUpdate

from fints_ledger.analyzer.settings.accounts import account_row
from fints_ledger.analyzer.settings_actions import (
    SaveResult,
    save_accounts,
    save_analyzer,
    save_archive,
    save_credential_file,
    save_credentials,
    save_fints,
    save_logging,
    save_notification,
    save_retry,
    save_smtp_password,
    save_sync,
    send_test_email,
)
from fints_ledger.app_state import AppState
from fints_ledger.config import AccountConfig

logger = logging.getLogger(__name__)


def register_settings_callbacks(app: Dash, state: AppState) -> None:
    """Bind every save / mutate callback for the Settings tab to *app*."""
    _bank_connection_callbacks(app, state)
    _accounts_callbacks(app, state)
    _sync_callbacks(app, state)
    _notification_callbacks(app, state)
    _advanced_callbacks(app, state)


def _bump_after(result: SaveResult, tick: int | None) -> Any:
    return _bump(tick) if result.ok else no_update


def _bump(tick: int | None) -> int:
    return int(tick or 0) + 1


# ---------------------------------------------------------------------------
# Bank connection — FinTS + Credentials
# ---------------------------------------------------------------------------


def _bank_connection_callbacks(app: Dash, state: AppState) -> None:
    @app.callback(
        Output("settings-fints-feedback", "children"),
        Output("settings-message", "children", allow_duplicate=True),
        Output("ui-reload-tick", "data", allow_duplicate=True),
        Input("btn-save-fints", "n_clicks"),
        State("settings-fints-endpoint", "value"),
        State("settings-fints-product-id", "value"),
        State("ui-reload-tick", "data"),
        prevent_initial_call=True,
    )
    def save_fints_cb(
        n_clicks: int,
        endpoint: str | None,
        product_id: str | None,
        tick: int | None,
    ) -> tuple[str, str, Any]:
        if not n_clicks:
            raise PreventUpdate
        res = save_fints(
            state,
            endpoint=endpoint or "",
            product_id=product_id or "",
        )
        return res.feedback, res.message, _bump_after(res, tick)

    @app.callback(
        Output("settings-cred-feedback", "children"),
        Output("settings-message", "children", allow_duplicate=True),
        Input("btn-save-credentials", "n_clicks"),
        State("settings-cred-username", "value"),
        State("settings-cred-pin", "value"),
        State("settings-cred-replace-all", "checked"),
        prevent_initial_call=True,
    )
    def save_credentials_cb(
        n_clicks: int,
        username: str | None,
        pin: str | None,
        replace_all: bool | None,
    ) -> tuple[str, str]:
        if not n_clicks:
            raise PreventUpdate
        res = save_credentials(
            state,
            username=username or "",
            pin=pin or "",
            replace_all=bool(replace_all),
        )
        return res.feedback, res.message


# ---------------------------------------------------------------------------
# Accounts — dynamic row editor
# ---------------------------------------------------------------------------


def _accounts_callbacks(app: Dash, state: AppState) -> None:
    @app.callback(
        Output("settings-accounts-rows", "children"),
        Output("settings-accounts-next-idx", "data"),
        Input("btn-account-add", "n_clicks"),
        Input({"type": "acct-del", "index": ALL}, "n_clicks"),
        State("settings-accounts-rows", "children"),
        State("settings-accounts-next-idx", "data"),
        State({"type": "acct-row", "index": ALL}, "id"),
        State({"type": "acct-iban", "index": ALL}, "value"),
        State({"type": "acct-label", "index": ALL}, "value"),
        prevent_initial_call=True,
    )
    def mutate_account_rows(
        _add_clicks: int,
        del_clicks: list[int | None],
        _current_children: list[Any] | None,
        next_idx: int | None,
        row_ids: list[dict[str, Any]] | None,
        ibans: list[str | None] | None,
        labels: list[str | None] | None,
    ) -> tuple[Any, int]:
        trig = callback_context.triggered_id

        row_ids = row_ids or []
        ibans = ibans or []
        labels = labels or []

        existing_rows: list[tuple[int, str, str]] = []
        for rid, iban, label in zip(row_ids, ibans, labels, strict=False):
            idx = int(rid.get("index", 0))
            existing_rows.append((idx, str(iban or ""), str(label or "")))

        next_index = int(next_idx or len(existing_rows))

        if trig == "btn-account-add":
            existing_rows.append((next_index, "", ""))
            next_index += 1
        elif isinstance(trig, dict) and trig.get("type") == "acct-del":
            target = int(trig.get("index", -1))
            del_n = next(
                (
                    n
                    for rid, n in zip(row_ids, del_clicks, strict=False)
                    if int(rid.get("index", -1)) == target
                ),
                0,
            )
            if not del_n:
                raise PreventUpdate
            existing_rows = [r for r in existing_rows if r[0] != target]
            if not existing_rows:
                existing_rows.append((next_index, "", ""))
                next_index += 1
        else:
            raise PreventUpdate

        children = [
            account_row(idx, AccountConfig(iban=iban, label=label))
            for idx, iban, label in existing_rows
        ]
        return children, next_index

    @app.callback(
        Output("settings-accounts-feedback", "children"),
        Output("settings-message", "children", allow_duplicate=True),
        Output("ui-reload-tick", "data", allow_duplicate=True),
        Input("btn-save-accounts", "n_clicks"),
        State({"type": "acct-iban", "index": ALL}, "value"),
        State({"type": "acct-label", "index": ALL}, "value"),
        State("ui-reload-tick", "data"),
        prevent_initial_call=True,
    )
    def save_accounts_cb(
        n_clicks: int,
        ibans: list[str | None] | None,
        labels: list[str | None] | None,
        tick: int | None,
    ) -> tuple[str, str, Any]:
        if not n_clicks:
            raise PreventUpdate
        rows = [
            {"iban": iban or "", "label": label or ""}
            for iban, label in zip(ibans or [], labels or [], strict=False)
        ]
        res = save_accounts(state, rows=rows)
        return res.feedback, res.message, _bump_after(res, tick)


# ---------------------------------------------------------------------------
# Sync
# ---------------------------------------------------------------------------


def _sync_callbacks(app: Dash, state: AppState) -> None:
    @app.callback(
        Output("settings-sync-feedback", "children"),
        Output("settings-message", "children", allow_duplicate=True),
        Output("ui-reload-tick", "data", allow_duplicate=True),
        Input("btn-save-sync", "n_clicks"),
        State("settings-sync-enabled", "checked"),
        State("settings-sync-interval", "value"),
        State("settings-sync-jitter", "value"),
        State("settings-sync-run-on-startup", "checked"),
        State("settings-sync-retry-in-schedule", "checked"),
        State("ui-reload-tick", "data"),
        prevent_initial_call=True,
    )
    def save_sync_cb(
        n_clicks: int,
        enabled: bool | None,
        interval: int | None,
        jitter: int | None,
        run_on_startup: bool | None,
        retry_in_schedule: bool | None,
        tick: int | None,
    ) -> tuple[str, str, Any]:
        if not n_clicks:
            raise PreventUpdate
        res = save_sync(
            state,
            sync={
                "enabled": bool(enabled),
                "interval_minutes": int(interval) if interval is not None else 60,
                "jitter_seconds": int(jitter) if jitter is not None else 0,
                "run_on_startup": bool(run_on_startup),
                "retry_in_schedule": bool(retry_in_schedule),
            },
        )
        return res.feedback, res.message, _bump_after(res, tick)


# ---------------------------------------------------------------------------
# Notifications
# ---------------------------------------------------------------------------


def _notification_callbacks(app: Dash, state: AppState) -> None:
    @app.callback(
        Output("settings-notif-feedback", "children"),
        Output("settings-message", "children", allow_duplicate=True),
        Output("ui-reload-tick", "data", allow_duplicate=True),
        Input("btn-save-notif", "n_clicks"),
        State("settings-notif-enabled", "checked"),
        State("settings-notif-host", "value"),
        State("settings-notif-port", "value"),
        State("settings-notif-tls", "checked"),
        State("settings-notif-username", "value"),
        State("settings-notif-from", "value"),
        State("settings-notif-to", "value"),
        State("settings-notif-prefix", "value"),
        State("ui-reload-tick", "data"),
        prevent_initial_call=True,
    )
    def save_notif_cb(
        n_clicks: int,
        enabled: bool | None,
        host: str | None,
        port: int | None,
        use_tls: bool | None,
        username: str | None,
        from_addr: str | None,
        to_raw: str | None,
        prefix: str | None,
        tick: int | None,
    ) -> tuple[str, str, Any]:
        if not n_clicks:
            raise PreventUpdate
        res = save_notification(
            state,
            notification={
                "enabled": bool(enabled),
                "smtp_host": (host or "").strip(),
                "smtp_port": int(port) if port is not None else 587,
                "smtp_use_tls": bool(use_tls),
                "smtp_username": (username or "").strip(),
                "from_address": (from_addr or "").strip(),
                "to_addresses": to_raw or "",
                "subject_prefix": (prefix or "").strip(),
            },
        )
        return res.feedback, res.message, _bump_after(res, tick)

    @app.callback(
        Output("settings-notif-smtp-feedback", "children"),
        Output("settings-message", "children", allow_duplicate=True),
        Input("btn-save-smtp-password", "n_clicks"),
        State("settings-notif-smtp-password", "value"),
        State("settings-notif-smtp-replace", "checked"),
        prevent_initial_call=True,
    )
    def save_smtp_password_cb(
        n_clicks: int,
        password: str | None,
        replace: bool | None,
    ) -> tuple[str, str]:
        if not n_clicks:
            raise PreventUpdate
        res = save_smtp_password(
            state,
            smtp_password=password or "",
            replace=bool(replace),
        )
        return res.feedback, res.message

    @app.callback(
        Output("settings-notif-test-hint", "children"),
        Input("btn-send-test-email", "n_clicks"),
        prevent_initial_call=True,
    )
    def send_test_email_cb(n_clicks: int) -> str:
        if not n_clicks:
            raise PreventUpdate
        return send_test_email(state)


# ---------------------------------------------------------------------------
# Advanced
# ---------------------------------------------------------------------------


def _advanced_callbacks(app: Dash, state: AppState) -> None:
    @app.callback(
        Output("settings-archive-feedback", "children"),
        Output("settings-message", "children", allow_duplicate=True),
        Output("ui-reload-tick", "data", allow_duplicate=True),
        Input("btn-save-archive", "n_clicks"),
        State("settings-archive-database", "value"),
        State("settings-archive-csv", "value"),
        State("ui-reload-tick", "data"),
        prevent_initial_call=True,
    )
    def save_archive_cb(
        n_clicks: int,
        database: str | None,
        csv_export: str | None,
        tick: int | None,
    ) -> tuple[str, str, Any]:
        if not n_clicks:
            raise PreventUpdate
        res = save_archive(
            state,
            archive={
                "database": (database or "").strip(),
                "csv_export": (csv_export or "").strip(),
            },
        )
        return res.feedback, res.message, _bump_after(res, tick)

    @app.callback(
        Output("settings-analyzer-feedback", "children"),
        Output("settings-message", "children", allow_duplicate=True),
        Output("ui-reload-tick", "data", allow_duplicate=True),
        Input("btn-save-analyzer", "n_clicks"),
        State("settings-analyzer-host", "value"),
        State("settings-analyzer-port", "value"),
        State("settings-analyzer-invests-db", "value"),
        State("ui-reload-tick", "data"),
        prevent_initial_call=True,
    )
    def save_analyzer_cb(
        n_clicks: int,
        host: str | None,
        port: int | None,
        invests_db: str | None,
        tick: int | None,
    ) -> tuple[str, str, Any]:
        if not n_clicks:
            raise PreventUpdate
        res = save_analyzer(
            state,
            analyzer={
                "host": (host or "").strip(),
                "port": int(port) if port is not None else 8050,
                "invests_database": (invests_db or "").strip(),
            },
        )
        return res.feedback, res.message, _bump_after(res, tick)

    @app.callback(
        Output("settings-logging-feedback", "children"),
        Output("settings-message", "children", allow_duplicate=True),
        Output("ui-reload-tick", "data", allow_duplicate=True),
        Input("btn-save-logging", "n_clicks"),
        State("settings-logging-level", "value"),
        State("settings-logging-file", "value"),
        State("settings-logging-max-bytes", "value"),
        State("settings-logging-backup-count", "value"),
        State("ui-reload-tick", "data"),
        prevent_initial_call=True,
    )
    def save_logging_cb(
        n_clicks: int,
        level: str | None,
        file: str | None,
        max_bytes: int | None,
        backup_count: int | None,
        tick: int | None,
    ) -> tuple[str, str, Any]:
        if not n_clicks:
            raise PreventUpdate
        res = save_logging(
            state,
            logging_section={
                "level": (level or "INFO").strip().upper(),
                "file": (file or "").strip(),
                "max_bytes": int(max_bytes) if max_bytes is not None else 1_000_000,
                "backup_count": int(backup_count) if backup_count is not None else 5,
            },
        )
        return res.feedback, res.message, _bump_after(res, tick)

    @app.callback(
        Output("settings-retry-feedback", "children"),
        Output("settings-message", "children", allow_duplicate=True),
        Output("ui-reload-tick", "data", allow_duplicate=True),
        Input("btn-save-retry", "n_clicks"),
        State("settings-retry-max-attempts", "value"),
        State("settings-retry-delay-minutes", "value"),
        State("ui-reload-tick", "data"),
        prevent_initial_call=True,
    )
    def save_retry_cb(
        n_clicks: int,
        max_attempts: int | None,
        delay_minutes: int | None,
        tick: int | None,
    ) -> tuple[str, str, Any]:
        if not n_clicks:
            raise PreventUpdate
        res = save_retry(
            state,
            retry={
                "max_attempts": int(max_attempts) if max_attempts is not None else 3,
                "delay_minutes": int(delay_minutes) if delay_minutes is not None else 10,
            },
        )
        return res.feedback, res.message, _bump_after(res, tick)

    @app.callback(
        Output("settings-credfile-feedback", "children"),
        Output("settings-message", "children", allow_duplicate=True),
        Output("ui-reload-tick", "data", allow_duplicate=True),
        Input("btn-save-credfile", "n_clicks"),
        State("settings-credfile-path", "value"),
        State("ui-reload-tick", "data"),
        prevent_initial_call=True,
    )
    def save_credfile_cb(
        n_clicks: int,
        path: str | None,
        tick: int | None,
    ) -> tuple[str, str, Any]:
        if not n_clicks:
            raise PreventUpdate
        res = save_credential_file(state, path=path or "")
        return res.feedback, res.message, _bump_after(res, tick)
