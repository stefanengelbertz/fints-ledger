"""Dash web UI for the Transaction Analyser.

Wires layout, callbacks, background fetch scheduler, and WSGI factory.
"""

from __future__ import annotations

import logging
import os
import threading
import time

import dash_ag_grid as dag
import dash_bootstrap_components as dbc
import dash_mantine_components as dmc
from dash import Dash

from fints_ledger.analyzer.callbacks import register_callbacks
from fints_ledger.analyzer.data_access import TransactionReader
from fints_ledger.analyzer.invest_store import InvestStore
from fints_ledger.analyzer.layout import build_layout
from fints_ledger.app_state import AppState
from fints_ledger.config import AppConfig
from fints_ledger.scheduler import FetchScheduler

__all__ = [
    "build_app",
    "close_analyzer_app",
    "create_analyzer_app",
    "create_wsgi_server",
]

logger = logging.getLogger(__name__)

_ASSETS_DIR = os.path.join(os.path.dirname(__file__), "assets")


def build_app(
    reader: TransactionReader,
    invest_store: InvestStore,
    iban_labels: dict[str, str],
    state: AppState,
) -> Dash:
    """Construct a ``Dash`` app backed by *reader*, *invest_store*, and *state*."""
    app = Dash(
        __name__,
        title="FinTS Ledger",
        suppress_callback_exceptions=True,
        external_stylesheets=[
            dbc.themes.BOOTSTRAP,
            # Legacy ag-grid theming so the className toggle (light / dark)
            # driven by the active-theme store keeps working.
            dag.themes.BASE,
            dag.themes.QUARTZ,
        ],
        assets_folder=_ASSETS_DIR,
    )

    layout, summaries = build_layout(reader, invest_store, iban_labels, state)
    app.layout = dmc.MantineProvider(
        id="mantine-provider",
        theme={
            "primaryColor": "blue",
            "fontFamily": "system-ui, -apple-system, 'Segoe UI', Roboto, 'Helvetica Neue', sans-serif",
            "defaultRadius": "md",
        },
        defaultColorScheme="light",
        children=layout,
    )

    register_callbacks(app, reader, invest_store, summaries, state)
    return app


def create_analyzer_app(cfg: AppConfig, state: AppState) -> Dash:
    """Create a Dash app with stores, callbacks, and :class:`FetchScheduler`."""
    reader = TransactionReader(cfg.archive.database)
    invest_store = InvestStore(cfg.analyzer.invests_database)
    iban_labels = {a.iban: (a.label or a.iban) for a in cfg.accounts}
    app = build_app(reader, invest_store, iban_labels, state)
    app._banking_reader = reader
    app._banking_invest_store = invest_store
    app._app_state = state

    sched = FetchScheduler(state)
    sched.start()
    state.set_scheduler(sched)
    app._fetch_scheduler = sched

    if cfg.sync.run_on_startup and state.is_unlocked():

        def _delayed_first_fetch() -> None:
            time.sleep(1.5)
            try:
                sched.trigger_now()
            except Exception:
                logger.debug("run_on_startup fetch failed", exc_info=True)

        threading.Thread(target=_delayed_first_fetch, daemon=True).start()

    return app


def close_analyzer_app(app: Dash) -> None:
    """Close data stores and stop the fetch scheduler (idempotent)."""
    sched = getattr(app, "_fetch_scheduler", None)
    if sched is not None:
        # APScheduler logs a noisy shutdown banner; silence it for the duration.
        logging.getLogger("apscheduler").disabled = True
        logging.getLogger("apscheduler.scheduler").disabled = True
        try:
            sched.shutdown(wait=True)
        finally:
            app._fetch_scheduler = None
            st = getattr(app, "_app_state", None)
            if st is not None:
                st.set_scheduler(None)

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


# Re-exported for the historical import path ``fints_ledger.analyzer.main.create_wsgi_server``.
# Imported lazily to avoid a circular import (wsgi imports back from this module).
from fints_ledger.analyzer.wsgi import create_wsgi_server  # noqa: E402
