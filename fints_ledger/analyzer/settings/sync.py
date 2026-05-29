"""Settings — scheduled fetch (APScheduler interval + flags)."""

from __future__ import annotations

from typing import Any

import dash_bootstrap_components as dbc
import dash_mantine_components as dmc
from dash import html

from fints_ledger.config import SyncConfig


def sync_panel(sync: SyncConfig) -> list[Any]:
    return [
        _schedule_card(sync),
        _trigger_card(),
    ]


def _schedule_card(sync: SyncConfig) -> dbc.Card:
    return dbc.Card(
        className="border-0 shadow-sm mb-3",
        children=dbc.CardBody(
            [
                html.H5("Schedule", className="fw-semibold mb-2"),
                html.P(
                    "Interval-based background fetch. Requires the master key to be unlocked "
                    "when a scheduled run starts.",
                    className="text-muted small",
                ),
                dmc.Switch(
                    id="settings-sync-enabled",
                    label="Enable scheduled fetch",
                    checked=sync.enabled,
                    mb="sm",
                ),
                _row_pair(
                    dmc.NumberInput(
                        id="settings-sync-interval",
                        label="Interval (minutes)",
                        value=sync.interval_minutes,
                        min=1,
                        step=1,
                    ),
                    dmc.NumberInput(
                        id="settings-sync-jitter",
                        label="Jitter (seconds)",
                        value=sync.jitter_seconds,
                        min=0,
                        step=1,
                    ),
                ),
                dmc.Switch(
                    id="settings-sync-run-on-startup",
                    label="Run a fetch on startup (when unlocked)",
                    checked=sync.run_on_startup,
                    mt="sm",
                    mb="xs",
                ),
                dmc.Switch(
                    id="settings-sync-retry-in-schedule",
                    label="Retry inside a scheduled run before failing",
                    checked=sync.retry_in_schedule,
                    mb="sm",
                ),
                dbc.Button(
                    "Save schedule",
                    id="btn-save-sync",
                    color="primary",
                    size="sm",
                    className="mt-2",
                ),
                html.P(
                    id="settings-sync-feedback",
                    className="small text-muted mt-2 mb-0",
                ),
            ]
        ),
    )


def _trigger_card() -> dbc.Card:
    return dbc.Card(
        className="border-0 shadow-sm mb-3",
        children=dbc.CardBody(
            [
                html.H5("Manual fetch", className="fw-semibold mb-2"),
                html.P(
                    "Trigger an immediate fetch outside the schedule. "
                    "Requires an unlocked master key.",
                    className="text-muted small",
                ),
                dbc.Button(
                    "Run fetch now",
                    id="btn-fetch-now",
                    color="primary",
                    size="sm",
                    className="me-2",
                ),
                html.P(id="fetch-now-hint", className="text-muted small mt-2 mb-0"),
                html.Hr(),
                html.P(id="settings-last-fetch", className="small mb-0 text-muted", children=""),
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
