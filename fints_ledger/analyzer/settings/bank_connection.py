"""Settings — FinTS endpoint + banking credentials (config.yaml + credentials.enc)."""

from __future__ import annotations

from typing import Any

import dash_bootstrap_components as dbc
import dash_mantine_components as dmc
from dash import html

from fints_ledger.config import FinTSConfig


def bank_connection_panel(fints: FinTSConfig, *, unlocked: bool) -> list[Any]:
    """FinTS endpoint card + banking credentials card (latter requires unlock)."""
    return [
        _fints_card(fints),
        _credentials_card(unlocked=unlocked),
    ]


def _fints_card(fints: FinTSConfig) -> dbc.Card:
    return dbc.Card(
        className="border-0 shadow-sm mb-3",
        children=dbc.CardBody(
            [
                html.H5("FinTS endpoint", className="fw-semibold mb-2"),
                html.P(
                    "Bank-specific FinTS server URL and product identifier. "
                    "The BLZ is derived automatically from the first DE-IBAN under Accounts.",
                    className="text-muted small",
                ),
                dmc.TextInput(
                    id="settings-fints-endpoint",
                    label="Endpoint URL",
                    value=fints.endpoint,
                    placeholder="https://bank.example/fints",
                    mb="sm",
                ),
                dmc.TextInput(
                    id="settings-fints-product-id",
                    label="Product ID",
                    value=fints.product_id,
                    placeholder="Registered product id",
                    mb="sm",
                ),
                dbc.Button(
                    "Save FinTS settings",
                    id="btn-save-fints",
                    color="primary",
                    size="sm",
                    className="mt-2",
                ),
                html.P(
                    id="settings-fints-feedback",
                    className="small text-muted mt-2 mb-0",
                ),
            ]
        ),
    )


def _credentials_card(*, unlocked: bool) -> dbc.Card:
    locked_hint: list[Any] = []
    if not unlocked:
        locked_hint = [
            dbc.Alert(
                "Unlock the master key via the header badge before editing credentials.",
                color="warning",
                className="py-2 small mb-2",
            )
        ]
    return dbc.Card(
        className="border-0 shadow-sm mb-3",
        children=dbc.CardBody(
            [
                html.H5("Banking credentials (credentials.enc)", className="fw-semibold mb-2"),
                html.P(
                    "Banking username and PIN are encrypted at rest. Saving here rewrites "
                    "credentials.enc using the unlocked master key. The SMTP password lives "
                    "on the Notifications tab.",
                    className="text-muted small",
                ),
                *locked_hint,
                dmc.TextInput(
                    id="settings-cred-username",
                    label="Banking username",
                    value="",
                    placeholder="(unchanged if empty)",
                    disabled=not unlocked,
                    mb="sm",
                ),
                dmc.PasswordInput(
                    id="settings-cred-pin",
                    label="Banking PIN",
                    value="",
                    placeholder="(unchanged if empty)",
                    disabled=not unlocked,
                    mb="sm",
                ),
                dmc.Checkbox(
                    id="settings-cred-replace-all",
                    label="Replace both fields (otherwise empty inputs keep their previous value)",
                    checked=False,
                    disabled=not unlocked,
                    mb="sm",
                ),
                dbc.Button(
                    "Save credentials",
                    id="btn-save-credentials",
                    color="primary",
                    size="sm",
                    disabled=not unlocked,
                ),
                html.P(
                    id="settings-cred-feedback",
                    className="small text-muted mt-2 mb-0",
                ),
            ]
        ),
    )
