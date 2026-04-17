"""Dash web UI for the Transaction Analyser.

This module is the public façade of the analyser package. Layout,
callbacks, and charts live in dedicated modules; here we only wire
them together into a ``Dash`` app and expose the CLI/WSGI entry points.

Public API (preserved for backward compatibility):

* :func:`build_app`           — construct a Dash app from data stores
* :func:`create_analyzer_app` — create an app from :class:`AppConfig`
* :func:`close_analyzer_app`  — dispose data stores attached to an app
* :func:`run_analyzer`        — launch Dash's dev server for local use
* :func:`create_wsgi_server`  — Gunicorn factory (re-exported from
  :mod:`fints_ledger.analyzer.wsgi`)
"""

from __future__ import annotations

import logging
import os

import dash_bootstrap_components as dbc
from dash import Dash

from fints_ledger.analyzer.callbacks import register_callbacks
from fints_ledger.analyzer.data_access import TransactionReader
from fints_ledger.analyzer.invest_store import InvestStore
from fints_ledger.analyzer.layout import build_layout
from fints_ledger.analyzer.wsgi import create_wsgi_server
from fints_ledger.config import AppConfig

__all__ = [
    "build_app",
    "create_analyzer_app",
    "close_analyzer_app",
    "run_analyzer",
    "create_wsgi_server",
]

logger = logging.getLogger(__name__)


def build_app(
    reader: TransactionReader,
    invest_store: InvestStore,
    iban_labels: dict[str, str],
) -> Dash:
    """Construct a ``Dash`` app backed by *reader* and *invest_store*."""
    assets_folder = os.path.join(os.path.dirname(__file__), "assets")
    app = Dash(
        __name__,
        title="Transaction Analyser",
        suppress_callback_exceptions=True,
        external_stylesheets=[dbc.themes.LUX],
        assets_folder=assets_folder,
    )

    layout, summaries = build_layout(reader, iban_labels)
    app.layout = layout

    register_callbacks(app, reader, invest_store, summaries)
    return app


def create_analyzer_app(cfg: AppConfig) -> Dash:
    """Create a Dash app instance with attached data stores for *cfg*."""
    reader = TransactionReader(cfg.archive.database)
    invest_store = InvestStore(cfg.analyzer.invests_database)
    iban_labels = {a.iban: (a.label or a.iban) for a in cfg.accounts}
    app = build_app(reader, invest_store, iban_labels)
    app._banking_reader = reader
    app._banking_invest_store = invest_store
    return app


def close_analyzer_app(app: Dash) -> None:
    """Close data stores attached to *app* (idempotent)."""
    reader = getattr(app, "_banking_reader", None)
    invest_store = getattr(app, "_banking_invest_store", None)

    if reader is not None:
        try:
            reader.close()
        finally:
            app._banking_reader = None

    if invest_store is not None:
        try:
            invest_store.close()
        finally:
            app._banking_invest_store = None


def run_analyzer(cfg: AppConfig) -> None:
    """Start the Dash server using paths and host/port from *cfg*."""
    app = create_analyzer_app(cfg)
    try:
        logger.info(
            "Starting Transaction Analyser on http://%s:%s/",
            cfg.analyzer.host,
            cfg.analyzer.port,
        )
        app.run(host=cfg.analyzer.host, port=cfg.analyzer.port, debug=False)
    finally:
        close_analyzer_app(app)
