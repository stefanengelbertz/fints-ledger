"""Settings — bank accounts (IBAN + label list editor)."""

from __future__ import annotations

from typing import Any

import dash_bootstrap_components as dbc
import dash_mantine_components as dmc
from dash import dcc, html
from dash_iconify import DashIconify

from fints_ledger.config import AccountConfig


def accounts_panel(accounts: list[AccountConfig]) -> list[Any]:
    """Editable account list. Empty state shows a single empty row."""
    if not accounts:
        accounts = [AccountConfig(iban="", label="")]
    rows = [account_row(idx, a) for idx, a in enumerate(accounts)]
    return [
        dbc.Card(
            className="border-0 shadow-sm mb-3",
            children=dbc.CardBody(
                [
                    html.H5("Bank accounts", className="fw-semibold mb-2"),
                    html.P(
                        "Each row maps an IBAN to a friendly label shown in the account dropdown.",
                        className="text-muted small",
                    ),
                    dcc.Store(id="settings-accounts-next-idx", data=len(rows)),
                    html.Div(
                        id="settings-accounts-rows",
                        className="d-flex flex-column gap-2 mb-2",
                        children=rows,
                    ),
                    html.Div(
                        className="d-flex gap-2 mt-3",
                        children=[
                            dbc.Button(
                                [
                                    DashIconify(
                                        icon="mdi:plus-circle-outline",
                                        width=18,
                                        className="me-1",
                                    ),
                                    "Add account",
                                ],
                                id="btn-account-add",
                                color="secondary",
                                outline=True,
                                size="sm",
                            ),
                            dbc.Button(
                                "Save accounts",
                                id="btn-save-accounts",
                                color="primary",
                                size="sm",
                            ),
                        ],
                    ),
                    html.P(
                        id="settings-accounts-feedback",
                        className="small text-muted mt-2 mb-0",
                    ),
                ]
            ),
        )
    ]


def account_row(idx: int, account: AccountConfig) -> html.Div:
    """Return a single IBAN+label editor row for *account* indexed at *idx*."""
    return html.Div(
        id={"type": "acct-row", "index": idx},
        className="d-flex flex-wrap align-items-center gap-2 acct-row",
        children=[
            dmc.TextInput(
                id={"type": "acct-iban", "index": idx},
                value=account.iban,
                placeholder="IBAN (e.g. DE89370400440532013000)",
                className="flex-grow-1",
                style={"minWidth": "260px"},
            ),
            dmc.TextInput(
                id={"type": "acct-label", "index": idx},
                value=account.label,
                placeholder="Label (e.g. Checking)",
                className="flex-grow-1",
                style={"minWidth": "180px"},
            ),
            dbc.Button(
                DashIconify(icon="mdi:delete-outline", width=18),
                id={"type": "acct-del", "index": idx},
                color="danger",
                outline=True,
                size="sm",
                title="Remove this account",
                n_clicks=0,
            ),
        ],
    )


