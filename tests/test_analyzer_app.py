"""Smoke tests for the Dash analyser factory."""

from __future__ import annotations

import pytest

dash = pytest.importorskip("dash")
pytest.importorskip("dash_bootstrap_components")
pytest.importorskip("dash_mantine_components")
pytest.importorskip("dash_ag_grid")
pytest.importorskip("plotly")


def _minimal_config_yaml() -> str:
    return (
        "fints:\n"
        '  blz: "12345678"\n'
        '  endpoint: "https://bank.example/fints"\n'
        '  product_id: "prod-id"\n'
        "accounts:\n"
        '  - iban: "DE89370400440532013000"\n'
        '    label: "Test account"\n'
    )


def test_create_analyzer_app_builds_layout_and_server(tmp_path) -> None:
    import dash_ag_grid as dag
    import dash_mantine_components as dmc

    from fints_ledger.analyzer.main import close_analyzer_app, create_analyzer_app
    from fints_ledger.app_state import AppState
    from fints_ledger.config import load_config

    cfg_file = tmp_path / "config.yaml"
    cfg_file.write_text(_minimal_config_yaml(), encoding="utf-8")
    cfg = load_config(cfg_file)
    state = AppState(cfg_file, cfg)

    app = create_analyzer_app(cfg, state)
    try:
        assert isinstance(app, dash.Dash)
        assert app.layout is not None
        assert app.server is not None
        assert getattr(app, "_banking_reader", None) is not None
        assert getattr(app, "_banking_invest_store", None) is not None
        assert getattr(app, "_app_state", None) is state
        assert isinstance(app.layout, dmc.MantineProvider)

        # Walk the layout and assert the new components are present.
        def _flatten(component):
            yield component
            children = getattr(component, "children", None)
            if children is None:
                return
            if isinstance(children, (list, tuple)):
                for child in children:
                    yield from _flatten(child)
            else:
                yield from _flatten(children)

        component_types = {
            type(node).__name__
            for node in _flatten(app.layout)
            if hasattr(node, "id") or hasattr(node, "children")
        }
        assert "AgGrid" in component_types
        assert any(name in component_types for name in ("Select", "DatePickerInput"))
        assert dag is not None  # imported for side-effect check
    finally:
        close_analyzer_app(app)

    close_analyzer_app(app)


def test_create_wsgi_server_exposes_flask(tmp_path) -> None:
    from fints_ledger.analyzer.wsgi import create_wsgi_server

    cfg_file = tmp_path / "config.yaml"
    cfg_file.write_text(_minimal_config_yaml(), encoding="utf-8")
    server = create_wsgi_server(cfg_file)
    assert server is not None
    assert hasattr(server, "wsgi_app")


def test_legacy_import_path_still_works() -> None:
    from fints_ledger.analyzer.main import create_wsgi_server as legacy

    assert callable(legacy)
