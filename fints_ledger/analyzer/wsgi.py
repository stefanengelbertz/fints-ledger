"""WSGI entry points for running the analyser under Gunicorn / uWSGI.

Keeping the factory in a dedicated module avoids pulling Dash boilerplate
through the package's ``__init__`` import path when a deployment only needs
the WSGI callable.
"""

from __future__ import annotations

import atexit
import os

from fints_ledger.config import load_config


def create_wsgi_server(config_path: str | os.PathLike[str] | None = None):
    """Gunicorn app factory: return the Flask WSGI server for the analyser.

    Two invocation styles are supported:

    * Callable-with-parens (works with Gunicorn ≥ 19)::

          gunicorn "fints_ledger.analyzer.wsgi:create_wsgi_server()"

    * Explicit ``--factory`` flag (requires Gunicorn ≥ 20.1)::

          gunicorn --factory "fints_ledger.analyzer.wsgi:create_wsgi_server"

    The shipped ``scripts/run-analyzer-gunicorn.sh`` launcher uses the parens
    form for broader compatibility with distribution-provided Gunicorn
    packages (e.g. Alpine's ``py3-gunicorn``).

    The legacy path ``fints_ledger.analyzer.main:create_wsgi_server`` also
    keeps working thanks to a re-export in :mod:`fints_ledger.analyzer.main`.
    """
    # Import lazily to keep module import lightweight (Dash is heavy).
    from fints_ledger.analyzer.main import close_analyzer_app, create_analyzer_app

    cfg = load_config(config_path)
    app = create_analyzer_app(cfg)
    # Gunicorn worker shutdown is process-based; atexit keeps local runs tidy.
    atexit.register(close_analyzer_app, app)
    return app.server
