"""Icon sidebar for primary navigation."""

from __future__ import annotations

import dash_bootstrap_components as dbc
from dash import html
from dash_iconify import DashIconify


def icon_sidebar() -> html.Div:
    """Narrow vertical nav (~56px icons) with tooltips."""
    def _nav_btn(icon: str, tid: str, tip: str) -> html.Div:
        return html.Div(
            className="sidebar-icon-wrap text-center mb-2",
            children=[
                dbc.Button(
                    DashIconify(icon=icon, width=26),
                    id=tid,
                    color="primary",
                    outline=True,
                    className="rounded-3 p-2 sidebar-icon-btn",
                    style={"width": "48px", "height": "48px"},
                ),
                dbc.Tooltip(tip, target=tid, placement="right"),
            ],
        )

    return html.Div(
        className=(
            "analyzer-icon-sidebar d-flex flex-column align-items-center py-2 "
            "border rounded-3 bg-body-secondary h-100"
        ),
        style={"minWidth": "56px", "maxWidth": "72px"},
        children=[
            _nav_btn("mdi:table-large", "sidebar-tab-tx", "Transactions"),
            _nav_btn("mdi:chart-timeline-variant", "sidebar-tab-bal", "Balance history"),
            _nav_btn("mdi:piggy-bank-outline", "sidebar-tab-inv", "Planned invests"),
            html.Hr(className="w-75 my-2 text-secondary"),
            _nav_btn("mdi:cog-outline", "sidebar-tab-set", "Settings"),
        ],
    )
