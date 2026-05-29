"""Planned invests tab."""

from __future__ import annotations

from typing import Any

from dash import dcc, html

from fints_ledger.analyzer.forms import planned_invests_form


def invests_tab_children() -> list[Any]:
    return [
        html.H2("Planned invests", className="h5 mb-2"),
        html.P(
            "Active and inactive planned investments. Amounts reduce the projected balance on the planned date.",
            className="text-muted small",
        ),
        dcc.Store(id="invest-refresh", data=0),
        html.Div(id="table-invests-wrapper", className="mb-3"),
        planned_invests_form(),
    ]
