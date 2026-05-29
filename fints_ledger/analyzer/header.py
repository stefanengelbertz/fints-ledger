"""Top application bar (sticky): title, account selector, status, actions."""

from __future__ import annotations

import dash_bootstrap_components as dbc
import dash_mantine_components as dmc
from dash import dcc, html


def top_app_bar(
    account_options: list[dict[str, str]],
    default_iban: str | None,
    *,
    unlocked: bool,
) -> html.Div:
    """Two-row sticky header: branding + account; status strip + actions."""
    lock_btn = dbc.Button(
        "⚠ Locked",
        id="btn-open-unlock-modal",
        color="warning",
        size="sm",
        outline=True,
        className="px-2",
    )
    unlocked_badge = dbc.Badge("Unlocked", color="success", className="px-2 py-2")
    return html.Div(
        className="top-app-bar border-bottom shadow-sm mb-3 sticky-top bg-body",
        style={"zIndex": 1040},
        children=[
            dbc.Container(
                fluid=True,
                className="py-2",
                children=[
                    dbc.Row(
                        className="align-items-center g-2 mb-1",
                        children=[
                            dbc.Col(
                                width=12,
                                md=4,
                                children=html.H1("FinTS Ledger", className="h4 app-title mb-0"),
                            ),
                            dbc.Col(
                                width=12,
                                md=5,
                                children=[
                                    dbc.Label("Account", className="small fw-semibold mb-1 d-block"),
                                    dmc.Select(
                                        id="account-dd",
                                        data=account_options,
                                        value=default_iban,
                                        clearable=False,
                                        searchable=True,
                                        nothingFoundMessage="No accounts",
                                        className="filter-dd-account",
                                        persistence=True,
                                        persistence_type="local",
                                    ),
                                ],
                            ),
                            dbc.Col(
                                width=12,
                                md=3,
                                className="text-md-end",
                                children=html.Div(
                                    id="header-lock-slot",
                                    children=[unlocked_badge if unlocked else lock_btn],
                                ),
                            ),
                        ],
                    ),
                    dbc.Row(
                        className="align-items-center g-2",
                        children=[
                            dbc.Col(
                                width=12,
                                md=8,
                                children=html.Div(
                                    id="header-status-strip",
                                    className="small text-muted",
                                    children="Loading status…",
                                ),
                            ),
                            dbc.Col(
                                width=12,
                                md=4,
                                className="text-md-end d-flex gap-2 justify-content-md-end flex-wrap",
                                children=[
                                    dbc.Button(
                                        "↻ Reload",
                                        id="btn-data-reload",
                                        color="secondary",
                                        size="sm",
                                        outline=True,
                                    ),
                                    dbc.Button(
                                        "🌙",
                                        id="btn-theme-toggle",
                                        color="secondary",
                                        size="sm",
                                        outline=True,
                                        title="Toggle light/dark",
                                    ),
                                ],
                            ),
                        ],
                    ),
                ],
            ),
            dcc.Interval(id="header-status-interval", interval=60_000, n_intervals=0),
            dcc.Store(id="ui-reload-tick", data=0),
            dcc.Store(id="theme-ui-ack", data=0),
            dcc.Store(id="active-theme", storage_type="local", data="light"),
        ],
    )
