"""Smoke tests for the Dash analyser factory.

These tests only exercise the wiring (layout + callback registration); they
do not start an HTTP server. They require the optional analyser extras to
be installed — if Dash is missing we skip gracefully.
"""

from __future__ import annotations

import pytest

dash = pytest.importorskip("dash")
pytest.importorskip("dash_bootstrap_components")
pytest.importorskip("plotly")
pytest.importorskip("dash_iconify")


def test_create_analyzer_app_builds_layout_and_server() -> None:
    from fints_ledger.analyzer.main import close_analyzer_app, create_analyzer_app
    from fints_ledger.config import get_demo_config

    cfg = get_demo_config()
    app = create_analyzer_app(cfg)
    try:
        assert isinstance(app, dash.Dash)
        assert app.layout is not None
        assert app.server is not None
        # Data stores must be attached for close_analyzer_app to pick them up.
        assert getattr(app, "_banking_reader", None) is not None
        assert getattr(app, "_banking_invest_store", None) is not None
    finally:
        close_analyzer_app(app)

    # Idempotent: calling close again must be safe.
    close_analyzer_app(app)


def test_create_wsgi_server_exposes_flask(tmp_path) -> None:
    from fints_ledger.analyzer.wsgi import create_wsgi_server

    cfg_file = tmp_path / "config.yaml"
    cfg_file.write_text(
        "fints:\n"
        '  blz: "12345678"\n'
        '  endpoint: "https://bank.example/fints"\n'
        '  product_id: "prod-id"\n'
        "accounts:\n"
        '  - iban: "DE89370400440532013000"\n'
        '    label: "Test account"\n',
        encoding="utf-8",
    )
    server = create_wsgi_server(cfg_file)
    assert server is not None
    # Flask exposes wsgi_app; that's enough to confirm WSGI callable.
    assert hasattr(server, "wsgi_app")


def test_legacy_import_path_still_works() -> None:
    """Scripts referencing the old module path must keep working."""
    from fints_ledger.analyzer.main import create_wsgi_server as legacy

    assert callable(legacy)
