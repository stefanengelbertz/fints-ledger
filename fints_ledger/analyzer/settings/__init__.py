"""Settings tab: section selector + panel outlet."""

from __future__ import annotations

from typing import Any

import dash_bootstrap_components as dbc
import dash_mantine_components as dmc
from dash import html

from fints_ledger.analyzer.settings.accounts import accounts_panel
from fints_ledger.analyzer.settings.advanced import advanced_panel
from fints_ledger.analyzer.settings.bank_connection import bank_connection_panel
from fints_ledger.analyzer.settings.notifications import notifications_panel
from fints_ledger.analyzer.settings.sync import sync_panel
from fints_ledger.app_state import AppState

_SECTION_OPTIONS: list[dict[str, str]] = [
    {"label": "Bank connection", "value": "bank"},
    {"label": "Accounts", "value": "accounts"},
    {"label": "Sync", "value": "sync"},
    {"label": "Notifications", "value": "notif"},
    {"label": "Advanced", "value": "advanced"},
]


def build_settings_panel(section: str, *, state: AppState, initial_yaml: str = "") -> list[Any]:
    """Return the body for *section*, freshly built from ``state.cfg``."""
    cfg = state.cfg
    unlocked = state.is_unlocked()
    if section == "bank":
        return bank_connection_panel(cfg.fints, unlocked=unlocked)
    if section == "accounts":
        return accounts_panel(cfg.accounts)
    if section == "sync":
        return sync_panel(cfg.sync)
    if section == "notif":
        return notifications_panel(cfg.notification, unlocked=unlocked)
    if section == "advanced":
        return advanced_panel(cfg, initial_yaml=initial_yaml)
    return bank_connection_panel(cfg.fints, unlocked=unlocked)


def settings_tab_children(*, state: AppState, initial_yaml: str = "") -> list[Any]:
    return [
        html.H2("Settings", className="h5 mb-2"),
        dbc.Toast(
            id="app-toast",
            header="Notice",
            is_open=False,
            dismissable=True,
            duration=4000,
            icon="primary",
            style={"position": "fixed", "bottom": 20, "right": 20, "width": 320, "zIndex": 1200},
        ),
        html.Div(id="settings-message", className="text-info small mb-2", children=""),
        dbc.Row(
            className="g-3",
            children=[
                dbc.Col(
                    width=12,
                    md=3,
                    className="settings-subnav-col",
                    children=[
                        html.P(
                            "Sections",
                            className="text-muted small text-uppercase fw-semibold mb-2",
                        ),
                        dmc.SegmentedControl(
                            id="settings-section",
                            data=list(_SECTION_OPTIONS),
                            value="bank",
                            orientation="vertical",
                            fullWidth=True,
                            color="blue",
                            className="settings-section-control",
                        ),
                    ],
                ),
                dbc.Col(
                    width=12,
                    md=9,
                    children=html.Div(
                        id="settings-panel-outlet",
                        children=build_settings_panel("bank", state=state, initial_yaml=initial_yaml),
                    ),
                ),
            ],
        ),
    ]
