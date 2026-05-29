"""Settings — email notifications (SMTP)."""

from __future__ import annotations

from typing import Any

import dash_bootstrap_components as dbc
import dash_mantine_components as dmc
from dash import html

from fints_ledger.config import NotificationConfig


def notifications_panel(notif: NotificationConfig, *, unlocked: bool) -> list[Any]:
    return [
        _form_card(notif),
        _smtp_password_card(unlocked=unlocked),
        _test_email_card(unlocked=unlocked),
    ]


def _smtp_password_card(*, unlocked: bool) -> dbc.Card:
    locked_hint: list[Any] = []
    if not unlocked:
        locked_hint = [
            dbc.Alert(
                "Unlock the master key via the header badge before editing the SMTP password.",
                color="warning",
                className="py-2 small mb-2",
            )
        ]
    return dbc.Card(
        className="border-0 shadow-sm mb-3",
        children=dbc.CardBody(
            [
                html.H5("SMTP password (credentials.enc)", className="fw-semibold mb-2"),
                html.P(
                    "Stored alongside the banking credentials. Leave empty and click Save "
                    "to clear the password, or tick the replace flag to overwrite.",
                    className="text-muted small",
                ),
                *locked_hint,
                dmc.PasswordInput(
                    id="settings-notif-smtp-password",
                    label="SMTP password",
                    value="",
                    placeholder="(unchanged if empty)",
                    disabled=not unlocked,
                    mb="sm",
                ),
                dmc.Checkbox(
                    id="settings-notif-smtp-replace",
                    label="Apply even if the field is empty (clears the stored password)",
                    checked=False,
                    disabled=not unlocked,
                    mb="sm",
                ),
                dbc.Button(
                    "Save SMTP password",
                    id="btn-save-smtp-password",
                    color="primary",
                    size="sm",
                    disabled=not unlocked,
                ),
                html.P(
                    id="settings-notif-smtp-feedback",
                    className="small text-muted mt-2 mb-0",
                ),
            ]
        ),
    )


def _form_card(notif: NotificationConfig) -> dbc.Card:
    return dbc.Card(
        className="border-0 shadow-sm mb-3",
        children=dbc.CardBody(
            [
                html.H5("SMTP notifications", className="fw-semibold mb-2"),
                html.P(
                    "Failure reports after all retry attempts. The SMTP password lives in "
                    "credentials.enc (Bank connection → Credentials).",
                    className="text-muted small",
                ),
                dmc.Switch(
                    id="settings-notif-enabled",
                    label="Send failure notifications",
                    checked=notif.enabled,
                    mb="sm",
                ),
                _row_pair(
                    dmc.TextInput(
                        id="settings-notif-host",
                        label="SMTP host",
                        value=notif.smtp_host,
                        placeholder="smtp.example.com",
                    ),
                    dmc.NumberInput(
                        id="settings-notif-port",
                        label="SMTP port",
                        value=notif.smtp_port,
                        min=1,
                        step=1,
                    ),
                ),
                dmc.Switch(
                    id="settings-notif-tls",
                    label="STARTTLS",
                    checked=notif.smtp_use_tls,
                    mb="sm",
                ),
                _row_pair(
                    dmc.TextInput(
                        id="settings-notif-username",
                        label="SMTP username",
                        value=notif.smtp_username,
                        placeholder="user@example.com",
                    ),
                    dmc.TextInput(
                        id="settings-notif-from",
                        label="From address",
                        value=notif.from_address,
                        placeholder="banking-bot@example.com",
                    ),
                ),
                dmc.Textarea(
                    id="settings-notif-to",
                    label="Recipient addresses (one per line)",
                    value="\n".join(notif.to_addresses),
                    autosize=True,
                    minRows=3,
                    mb="sm",
                ),
                dmc.TextInput(
                    id="settings-notif-prefix",
                    label="Subject prefix",
                    value=notif.subject_prefix,
                    placeholder="[FinTS Ledger]",
                    mb="sm",
                ),
                dbc.Button(
                    "Save notification settings",
                    id="btn-save-notif",
                    color="primary",
                    size="sm",
                    className="mt-2",
                ),
                html.P(
                    id="settings-notif-feedback",
                    className="small text-muted mt-2 mb-0",
                ),
            ]
        ),
    )


def _test_email_card(*, unlocked: bool) -> dbc.Card:
    return dbc.Card(
        className="border-0 shadow-sm mb-3",
        children=dbc.CardBody(
            [
                html.H5("Send test email", className="fw-semibold mb-2"),
                html.P(
                    "Uses the credentials currently stored in credentials.enc to verify the SMTP setup.",
                    className="text-muted small",
                ),
                dbc.Button(
                    "Send test email",
                    id="btn-send-test-email",
                    color="secondary",
                    outline=True,
                    size="sm",
                    disabled=not unlocked,
                ),
                html.P(
                    id="settings-notif-test-hint",
                    className="small text-muted mt-2 mb-0",
                    children=(
                        ""
                        if unlocked
                        else "Unlock the master key first — the SMTP password lives in credentials.enc."
                    ),
                ),
            ]
        ),
    )


def _row_pair(left: Any, right: Any) -> dbc.Row:
    return dbc.Row(
        className="g-2",
        children=[
            dbc.Col(width=12, md=6, children=left),
            dbc.Col(width=12, md=6, children=right),
        ],
    )
