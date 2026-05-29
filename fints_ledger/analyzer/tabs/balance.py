"""Balance history tab."""

from __future__ import annotations

from typing import Any

from dash import dcc, html


def balance_tab_children() -> list[Any]:
    return [
        html.H2("Balance history", className="h5 mb-2"),
        html.P(
            "Step function based on bank-supplied balance snapshots.",
            className="text-muted small mb-1",
        ),
        html.P(
            "Dashed: latest snapshot projected forward via active planned invests.",
            className="text-muted small mb-2",
        ),
        html.P(
            "Hover any point to see exact value, source and delta to previous.",
            className="text-muted small fst-italic mb-2",
        ),
        dcc.Loading(
            id="loading-balance-chart",
            type="circle",
            color="primary",
            children=[dcc.Graph(id="graph-balance", className="dash-graph")],
        ),
    ]
