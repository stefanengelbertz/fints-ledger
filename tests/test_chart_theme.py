"""Unit tests for the centralised Plotly figure theming."""

from __future__ import annotations

import plotly.graph_objects as go

from fints_ledger.analyzer.chart_theme import apply_chart_theme, chart_palette


def test_chart_palette_distinct_light_dark() -> None:
    light = chart_palette("light")
    dark = chart_palette("dark")
    assert light["paper_bgcolor"] != dark["paper_bgcolor"]
    assert light["font_color"] != dark["font_color"]


def test_apply_chart_theme_light_sets_paper_and_font() -> None:
    fig = go.Figure()
    apply_chart_theme(fig, theme="light")
    layout = fig.layout
    assert layout.paper_bgcolor == "#ffffff"
    assert layout.plot_bgcolor == "#fafafa"
    assert layout.font.color == "#212529"


def test_apply_chart_theme_dark_sets_paper_and_font() -> None:
    fig = go.Figure()
    apply_chart_theme(fig, theme="dark")
    layout = fig.layout
    assert layout.paper_bgcolor == "#1e2124"
    assert layout.plot_bgcolor == "#1a1d21"
    assert layout.font.color == "#e8eaed"


def test_apply_chart_theme_height_passthrough() -> None:
    fig = go.Figure()
    apply_chart_theme(fig, theme="light", height=600)
    assert fig.layout.height == 600


def test_apply_chart_theme_returns_same_figure() -> None:
    fig = go.Figure()
    result = apply_chart_theme(fig, theme="dark")
    assert result is fig


def test_apply_chart_theme_unknown_theme_falls_back_to_light() -> None:
    fig = go.Figure()
    apply_chart_theme(fig, theme="midnight")  # type: ignore[arg-type]
    assert fig.layout.paper_bgcolor == "#ffffff"


def test_apply_chart_theme_sets_axis_grid_and_tick_colors() -> None:
    fig = go.Figure()
    apply_chart_theme(fig, theme="dark")
    assert fig.layout.xaxis.gridcolor == "#3d4349"
    assert fig.layout.yaxis.gridcolor == "#3d4349"
    assert fig.layout.xaxis.tickfont.color == "#e8eaed"
