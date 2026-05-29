"""HTTP server entry: Gunicorn (workers=1) or Flask dev fallback."""

from __future__ import annotations

import logging
import os
from pathlib import Path

from fints_ledger.app_state import AppState
from fints_ledger.config import AppConfig, load_config
from fints_ledger.credential_store import resolve_master_key

logger = logging.getLogger(__name__)


def _parse_bind(bind: str) -> tuple[str, int]:
    bind = (bind or "127.0.0.1:8050").strip()
    if ":" in bind:
        host, _, port_s = bind.rpartition(":")
        return host.strip() or "127.0.0.1", int(port_s)
    return bind, 8050


def _base_dir() -> Path:
    override = os.environ.get("FINTS_LEDGER_HOME")
    if override:
        return Path(override).expanduser().resolve()
    return Path.cwd().resolve()


def load_config_and_state(config_path: str | Path | None = None) -> tuple[AppConfig, AppState]:
    """Load YAML config and construct :class:`AppState`."""
    base = _base_dir()
    path = Path(config_path) if config_path else base / "config.yaml"
    if not path.is_absolute():
        path = base / path
    cfg = load_config(path)
    state = AppState(path, cfg)
    return cfg, state


def run(cfg: AppConfig, state: AppState) -> None:
    """Start Gunicorn (workers=1) or fall back to the Flask dev server on Windows."""
    bind_raw = os.environ.get("FINTS_LEDGER_BIND", f"{cfg.analyzer.host}:{cfg.analyzer.port}")
    host, port = _parse_bind(bind_raw)
    timeout_s = int(os.environ.get("FINTS_LEDGER_TIMEOUT", "120"))

    # Resolve the master key from file/env into AppState before the app boots
    # (web-only unlock stays None when neither source is configured).
    if not state.is_unlocked():
        mk = resolve_master_key(_base_dir())
        if mk:
            state.set_master_key(mk)

    try:
        from gunicorn.app.base import BaseApplication

        class StandaloneApplication(BaseApplication):  # type: ignore[misc]
            def __init__(self, app_object, options: dict | None = None):
                self.options = options or {}
                self.application = app_object
                super().__init__()

            def load_config(self) -> None:
                for k, v in self.options.items():
                    if k in self.cfg.settings and v is not None:
                        self.cfg.set(k.lower(), v)

            def load(self):
                return self.application

        from fints_ledger.analyzer.wsgi import create_wsgi_server

        opts = {
            "bind": f"{host}:{port}",
            "workers": 1,
            "timeout": timeout_s,
            "accesslog": "-",
            "errorlog": "-",
        }
        logger.info("Starting Gunicorn on http://%s:%s/ (workers=1)", host, port)
        StandaloneApplication(create_wsgi_server(state), opts).run()

    except ImportError:
        logger.warning(
            "Gunicorn not available or not supported on this platform — "
            "falling back to Flask development server (not for production).",
        )
        from fints_ledger.analyzer.main import close_analyzer_app, create_analyzer_app

        dash_app = create_analyzer_app(cfg, state)
        try:
            dash_app.run(host=host, port=port, debug=False)
        finally:
            close_analyzer_app(dash_app)
