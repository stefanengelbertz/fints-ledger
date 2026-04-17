"""Dash form builders for the analyser UI.

Currently exposes the Planned-Invests ``Add / edit`` form, which has its
own ``.planned-invest-form`` scope in ``assets/app.css`` (for dark-mode
overrides).
"""

from __future__ import annotations

from typing import Any

import dash_bootstrap_components as dbc
from dash import dcc, html
from dash_iconify import DashIconify


def planned_invests_form() -> html.Div:
    """Add / edit form for a single planned invest entry."""
    return html.Div(
        className="planned-invest-form",
        children=[
            html.H5("Add / edit", className="h6 mt-3 mb-2 invest-add-edit-heading"),
            dcc.Store(id="invest-edit-id", data=None),
            html.Table(
                className="invest-form-table invest-form-section w-100",
                style={"maxWidth": "520px"},
                children=[
                    _form_row(
                        "Name",
                        dbc.Input(
                            id="invest-field-name",
                            type="text",
                            placeholder="Label",
                            className="form-control w-100",
                            style={"maxWidth": "360px"},
                        ),
                    ),
                    _form_row(
                        "Planned date",
                        dcc.DatePickerSingle(
                            id="invest-field-date",
                            display_format="YYYY-MM-DD",
                            className="w-100",
                        ),
                    ),
                    _form_row(
                        "Amount",
                        dbc.Input(
                            id="invest-field-amount",
                            type="number",
                            placeholder="0.00",
                            step="0.01",
                            className="form-control",
                            style={"maxWidth": "160px"},
                        ),
                    ),
                    _form_row(
                        "Active",
                        dcc.Checklist(
                            id="invest-field-active",
                            options=[{"label": "Active", "value": "on"}],
                            value=["on"],
                            className="mb-0 invest-active-form-check",
                            inputClassName="form-check-input me-1",
                            labelClassName="form-check-label",
                        ),
                        cell_class="invest-form-active-cell",
                    ),
                ],
            ),
            dbc.Button(
                [
                    DashIconify(icon="mdi:plus-circle-outline", width=22, className="me-1"),
                    "Add",
                ],
                id="btn-invest-add",
                n_clicks=0,
                color="primary",
                className="mt-2 btn-invest-add",
            ),
            html.Div(
                id="invest-feedback",
                className="feedback-area small invest-feedback-text mt-2",
            ),
        ],
    )


def _form_row(label: str, control: Any, *, cell_class: str | None = None) -> html.Tr:
    """Table row used by the planned-invests form: ``<label> | <control>``."""
    td_control = (
        html.Td(className=cell_class, children=[control])
        if cell_class is not None
        else html.Td(control)
    )
    return html.Tr(
        [
            html.Td(dbc.Label(label, className="mb-0")),
            td_control,
        ]
    )
