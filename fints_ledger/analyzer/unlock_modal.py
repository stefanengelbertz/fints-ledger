"""Master-key unlock modal (triggered from header when locked)."""

from __future__ import annotations

import dash_bootstrap_components as dbc
from dash import html


def unlock_modal() -> dbc.Modal:
    return dbc.Modal(
        id="unlock-modal",
        is_open=False,
        centered=True,
        children=[
            dbc.ModalHeader(dbc.ModalTitle("Unlock credentials")),
            dbc.ModalBody(
                [
                    html.P(
                        "Enter the banking master password to decrypt credentials.enc for this session.",
                        className="text-muted small",
                    ),
                    dbc.Input(
                        id="unlock-modal-password",
                        type="password",
                        placeholder="Master password",
                        className="mb-2",
                    ),
                ]
            ),
            dbc.ModalFooter(
                [
                    dbc.Button("Cancel", id="btn-unlock-cancel", color="secondary", outline=True, className="me-2"),
                    dbc.Button("Unlock", id="btn-unlock-modal-submit", color="primary"),
                ]
            ),
        ],
    )
