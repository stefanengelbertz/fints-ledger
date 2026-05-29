"""WSGI entry points for running the analyser under Gunicorn."""

from __future__ import annotations

import atexit
import os
from pathlib import Path

from fints_ledger.app_state import AppState
from fints_ledger.config import load_config


def create_wsgi_server(config_path: str | os.PathLike[str] | None = None, *, app_state: AppState | None = None):
    """Return the Flask/WSGI server for the Dash app.

    Pass either:

    * ``app_state`` — preferred for the all-in-one service; or
    * ``config_path`` — loads YAML and builds :class:`AppState` (tests / legacy).
    * A lone positional :class:`AppState` instance (``create_wsgi_server(state)``).
    """
    # Import lazily — Dash is heavy.
    from fints_ledger.analyzer.main import close_analyzer_app, create_analyzer_app

    if app_state is not None:
        state = app_state
        cfg = state.cfg
    elif isinstance(config_path, AppState):
        state = config_path
        cfg = state.cfg
    else:
        base = Path(os.environ.get("FINTS_LEDGER_HOME", Path.cwd()))
        p = Path(config_path) if config_path is not None else base / "config.yaml"
        if not p.is_absolute():
            p = (base / p).resolve()
        else:
            p = p.resolve()
        cfg = load_config(p)
        state = AppState(p, cfg)

    app = create_analyzer_app(cfg, state)
    atexit.register(close_analyzer_app, app)
    return app.server
