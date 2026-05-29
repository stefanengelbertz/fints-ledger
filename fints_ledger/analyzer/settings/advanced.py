"""Settings — advanced (archive, analyzer, logging, retry, credential file, tools, reset)."""

from __future__ import annotations

from typing import Any

import dash_bootstrap_components as dbc
import dash_mantine_components as dmc
from dash import html

from fints_ledger.config import AppConfig

_LOG_LEVELS = ["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"]


def advanced_panel(cfg: AppConfig, *, initial_yaml: str = "") -> list[Any]:
    return [
        _archive_card(cfg),
        _analyzer_card(cfg),
        _logging_card(cfg),
        _retry_card(cfg),
        _credential_file_card(cfg),
        _tools_card(initial_yaml=initial_yaml),
        _reset_card(),
    ]


def _archive_card(cfg: AppConfig) -> dbc.Card:
    return _section_card(
        title="Archive",
        description="SQLite database for transactions and CSV export path.",
        restart_note="Changing the database path requires a restart to take effect.",
        children=[
            dmc.TextInput(
                id="settings-archive-database",
                label="Database (SQLite)",
                value=str(cfg.archive.database),
                mb="sm",
            ),
            dmc.TextInput(
                id="settings-archive-csv",
                label="CSV export path",
                value=str(cfg.archive.csv_export),
                mb="sm",
            ),
        ],
        save_id="btn-save-archive",
        feedback_id="settings-archive-feedback",
    )


def _analyzer_card(cfg: AppConfig) -> dbc.Card:
    return _section_card(
        title="Analyzer (web UI)",
        description="Bind host/port for the Dash UI and the planned-invests database.",
        restart_note="Host, port and invests database take effect on the next restart.",
        children=[
            _row_pair(
                dmc.TextInput(
                    id="settings-analyzer-host",
                    label="Host",
                    value=cfg.analyzer.host,
                ),
                dmc.NumberInput(
                    id="settings-analyzer-port",
                    label="Port",
                    value=cfg.analyzer.port,
                    min=1,
                    step=1,
                ),
            ),
            dmc.TextInput(
                id="settings-analyzer-invests-db",
                label="Invests database",
                value=str(cfg.analyzer.invests_database),
                mt="sm",
                mb="sm",
            ),
        ],
        save_id="btn-save-analyzer",
        feedback_id="settings-analyzer-feedback",
    )


def _logging_card(cfg: AppConfig) -> dbc.Card:
    return _section_card(
        title="Logging",
        description="Rotating file logger configuration.",
        restart_note="File path and rotation parameters take effect on the next restart.",
        children=[
            dmc.Select(
                id="settings-logging-level",
                label="Level",
                value=cfg.logging.level,
                data=_LOG_LEVELS,
                allowDeselect=False,
                mb="sm",
            ),
            dmc.TextInput(
                id="settings-logging-file",
                label="Log file",
                value=str(cfg.logging.file),
                mb="sm",
            ),
            _row_pair(
                dmc.NumberInput(
                    id="settings-logging-max-bytes",
                    label="Max bytes per file",
                    value=cfg.logging.max_bytes,
                    min=1024,
                    step=1024,
                ),
                dmc.NumberInput(
                    id="settings-logging-backup-count",
                    label="Backup count",
                    value=cfg.logging.backup_count,
                    min=0,
                    step=1,
                ),
            ),
        ],
        save_id="btn-save-logging",
        feedback_id="settings-logging-feedback",
    )


def _retry_card(cfg: AppConfig) -> dbc.Card:
    return _section_card(
        title="Retry",
        description="Behaviour when a fetch attempt fails.",
        restart_note=None,
        children=[
            _row_pair(
                dmc.NumberInput(
                    id="settings-retry-max-attempts",
                    label="Max attempts",
                    value=cfg.retry.max_attempts,
                    min=1,
                    step=1,
                ),
                dmc.NumberInput(
                    id="settings-retry-delay-minutes",
                    label="Delay (minutes)",
                    value=cfg.retry.delay_minutes,
                    min=0,
                    step=1,
                ),
            ),
        ],
        save_id="btn-save-retry",
        feedback_id="settings-retry-feedback",
    )


def _credential_file_card(cfg: AppConfig) -> dbc.Card:
    return _section_card(
        title="Credential file",
        description="Location of the encrypted credentials.enc blob.",
        restart_note="Restart the app after moving the credential file.",
        children=[
            dmc.TextInput(
                id="settings-credfile-path",
                label="Credential file path",
                value=str(cfg.credential_file),
                mb="sm",
            ),
        ],
        save_id="btn-save-credfile",
        feedback_id="settings-credfile-feedback",
    )


def _tools_card(*, initial_yaml: str) -> dbc.Card:
    return dbc.Card(
        className="border-0 shadow-sm mb-3",
        children=dbc.CardBody(
            [
                html.H5("Tools", className="fw-semibold mb-2"),
                html.P(
                    "Raw configuration editor as an escape hatch. Invalid YAML or missing "
                    "keys will be rejected; a backup is written to config.yaml.bak.",
                    className="text-muted small",
                ),
                dmc.Textarea(
                    id="settings-yaml-editor",
                    value=initial_yaml,
                    autosize=False,
                    minRows=10,
                    styles={"input": {"fontFamily": "ui-monospace, SFMono-Regular, Menlo, monospace", "fontSize": "0.85rem"}},
                    style={"width": "100%"},
                ),
                html.Div(
                    className="d-flex gap-2 mt-2",
                    children=[
                        dbc.Button(
                            "Reload from disk",
                            id="btn-yaml-reload",
                            color="secondary",
                            outline=True,
                            size="sm",
                        ),
                        dbc.Button(
                            "Save raw YAML",
                            id="btn-yaml-save",
                            color="primary",
                            size="sm",
                        ),
                    ],
                ),
            ]
        ),
    )


def _reset_card() -> dbc.Card:
    return dbc.Card(
        className="border-danger border shadow-sm mb-3",
        children=dbc.CardBody(
            [
                html.H5("Reset settings", className="fw-semibold text-danger"),
                html.P(
                    "Resetting local data removes SQLite archives under var/data/. "
                    "Use shell or maintenance helpers until a confirmation modal is added.",
                    className="text-muted small mb-0",
                ),
            ]
        ),
    )


def _section_card(
    *,
    title: str,
    description: str,
    restart_note: str | None,
    children: list[Any],
    save_id: str,
    feedback_id: str,
) -> dbc.Card:
    extras: list[Any] = []
    if restart_note:
        extras.append(
            dbc.Alert(restart_note, color="info", className="py-2 small mb-2")
        )
    return dbc.Card(
        className="border-0 shadow-sm mb-3",
        children=dbc.CardBody(
            [
                html.H5(title, className="fw-semibold mb-2"),
                html.P(description, className="text-muted small"),
                *extras,
                *children,
                dbc.Button(
                    f"Save {title.lower()}",
                    id=save_id,
                    color="primary",
                    size="sm",
                    className="mt-2",
                ),
                html.P(
                    id=feedback_id,
                    className="small text-muted mt-2 mb-0",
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
