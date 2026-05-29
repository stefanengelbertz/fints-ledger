"""Centralised Plotly theming for light/dark colour schemes.

The analyzer used to patch chart appearance through CSS selectors that
targeted Plotly's internal SVG classes (``.dash-graph .plotly .main-svg``).
That approach broke on Plotly version upgrades and required ``!important``
overrides. This module instead supplies a proper figure-level template so
chart colours follow the application theme natively.

Callers pass ``theme="light"`` or ``theme="dark"`` to
:func:`apply_chart_theme`; the figure is mutated in place and also
returned for fluent use.
"""

from __future__ import annotations

from typing import Any

import plotly.graph_objects as go

__all__ = ["apply_chart_theme", "chart_palette"]

_BASE_LAYOUT: dict[str, Any] = {
    "font": {
        "family": "system-ui, -apple-system, 'Segoe UI', Roboto, 'Helvetica Neue', sans-serif",
        "size": 12,
    },
    "margin": {"l": 48, "r": 24, "t": 56, "b": 48},
    "hovermode": "x unified",
    "legend": {
        "orientation": "h",
        "yanchor": "bottom",
        "y": 1.02,
        "xanchor": "right",
        "x": 1,
    },
}

_LIGHT: dict[str, Any] = {
    "template": "plotly_white",
    "paper_bgcolor": "#ffffff",
    "plot_bgcolor": "#fafafa",
    "font_color": "#212529",
    "axis_grid": "#e9ecef",
    "axis_line": "#ced4da",
    "axis_tick": "#212529",
}

_DARK: dict[str, Any] = {
    "template": "plotly_dark",
    "paper_bgcolor": "#1e2124",
    "plot_bgcolor": "#1a1d21",
    "font_color": "#e8eaed",
    "axis_grid": "#3d4349",
    "axis_line": "#495057",
    "axis_tick": "#e8eaed",
}


def chart_palette(theme: str) -> dict[str, Any]:
    """Return the colour palette dict for *theme* (``light`` or ``dark``)."""
    return dict(_DARK) if theme == "dark" else dict(_LIGHT)


def apply_chart_theme(fig: go.Figure, *, theme: str = "light", height: int = 420) -> go.Figure:
    """Apply the application chart theme to *fig* (modifies in place)."""
    palette = chart_palette(theme)
    axis_props: dict[str, Any] = {
        "gridcolor": palette["axis_grid"],
        "linecolor": palette["axis_line"],
        "tickcolor": palette["axis_line"],
        "zerolinecolor": palette["axis_grid"],
        "tickfont": {"color": palette["axis_tick"]},
        "title_font": {"color": palette["font_color"]},
    }
    fig.update_layout(
        template=palette["template"],
        height=height,
        paper_bgcolor=palette["paper_bgcolor"],
        plot_bgcolor=palette["plot_bgcolor"],
        font={**_BASE_LAYOUT["font"], "color": palette["font_color"]},
        title_font={"color": palette["font_color"]},
        legend={**_BASE_LAYOUT["legend"], "font": {"color": palette["font_color"]}},
        margin=_BASE_LAYOUT["margin"],
        hovermode=_BASE_LAYOUT["hovermode"],
        xaxis=axis_props,
        yaxis=axis_props,
    )
    return fig
