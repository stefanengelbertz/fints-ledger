"""Plotly figure builders — balance history from bank anchors only (past step function)."""

from __future__ import annotations

from collections import OrderedDict
from datetime import date
from decimal import Decimal

import plotly.graph_objects as go

from fints_ledger.analyzer.chart_theme import apply_chart_theme
from fints_ledger.analyzer.data_access import TransactionReader
from fints_ledger.analyzer.invest_store import InvestStore
from fints_ledger.database import BalanceAnchor


def empty_figure(message: str, *, theme: str = "light") -> go.Figure:
    fig = go.Figure()
    fig.update_layout(title=message, xaxis_title="Date", yaxis_title="Balance")
    return apply_chart_theme(fig, theme=theme)


def _collapse_anchors(anchors: list[BalanceAnchor]) -> list[BalanceAnchor]:
    by_day: OrderedDict[date, BalanceAnchor] = OrderedDict()
    for a in sorted(anchors, key=lambda x: x.anchor_date):
        by_day[a.anchor_date] = a
    return list(by_day.values())


def _anchor_step_series(
    collapsed: list[BalanceAnchor],
    date_from: date,
    date_to: date,
) -> tuple[list[date], list[float], str]:
    """Past booked balance as HV steps between bank anchors (window-clipped)."""
    if not collapsed:
        return [], [], "EUR"

    currency = collapsed[-1].currency

    before = [a for a in collapsed if a.anchor_date <= date_from]
    if before:
        y0 = before[-1].booked
    else:
        y0 = collapsed[0].booked

    xs: list[date] = [date_from]
    ys: list[float] = [float(y0)]
    current = y0

    for a in collapsed:
        if a.anchor_date <= date_from:
            continue
        if a.anchor_date > date_to:
            break
        xs.append(a.anchor_date)
        ys.append(float(current))
        xs.append(a.anchor_date)
        ys.append(float(a.booked))
        current = a.booked

    if xs[-1] != date_to:
        xs.append(date_to)
        ys.append(float(current))

    return xs, ys, currency


def _future_invest_steps(
    invest_store: InvestStore,
    iban: str,
    proj_start: date,
    proj_end: date,
    baseline: Decimal,
) -> tuple[list[date], list[float]]:
    """Dashed forward balance: baseline minus active invests on each date."""
    rows = invest_store.list_for_account(iban, include_inactive=False)
    events: list[tuple[date, Decimal]] = []
    for inv in rows:
        d = date.fromisoformat(inv["date"])
        if proj_start <= d <= proj_end:
            events.append((d, Decimal(inv["amount"])))
    events.sort(key=lambda x: x[0])

    xs: list[date] = [proj_start]
    ys: list[float] = [float(baseline)]
    running = baseline
    for d, amt in events:
        xs.append(d)
        ys.append(float(running))
        running -= amt
        xs.append(d)
        ys.append(float(running))

    if xs[-1] != proj_end:
        xs.append(proj_end)
        ys.append(float(running))

    return xs, ys


def build_balance_figure(
    reader: TransactionReader,
    invest_store: InvestStore,
    iban: str | None,
    date_from: date | None,
    date_to: date | None,
    *,
    theme: str = "light",
) -> go.Figure:
    if not iban or not reader.is_available():
        return empty_figure("No data to display.", theme=theme)

    raw_anchors = reader.get_anchors(iban, None, None)
    if not raw_anchors:
        return empty_figure(
            "No balance snapshots available — run a fetch to record one.",
            theme=theme,
        )

    if date_from is None or date_to is None:
        return empty_figure("Select a date range.", theme=theme)

    collapsed = _collapse_anchors(raw_anchors)
    xs, ys, currency = _anchor_step_series(collapsed, date_from, date_to)
    if not xs:
        return empty_figure("No anchors in the selected date range.", theme=theme)

    latest = reader.get_latest_anchor(iban) or collapsed[-1]
    today = date.today()

    fig = go.Figure()
    fig.add_trace(
        go.Scatter(
            x=xs,
            y=ys,
            mode="lines",
            name="Booked (anchors)",
            line=dict(width=2, color="#1f77b4"),
            line_shape="hv",
        )
    )

    markers_x: list[date] = []
    markers_y: list[float] = []
    markers_src: list[str] = []
    for a in collapsed:
        if date_from <= a.anchor_date <= date_to:
            markers_x.append(a.anchor_date)
            markers_y.append(float(a.booked))
            markers_src.append(a.source)

    if markers_x:
        fig.add_trace(
            go.Scatter(
                x=markers_x,
                y=markers_y,
                mode="markers",
                name="Anchor points",
                marker=dict(size=9, color="#1f77b4", symbol="circle"),
                hovertemplate="%{x|%Y-%m-%d}<br>Booked: %{y:.2f} "
                + currency
                + "<br>Source: %{customdata}<extra></extra>",
                customdata=markers_src,
            )
        )

    proj_start = max(today, date_from)
    proj_end = date_to
    if proj_end >= proj_start:
        bx, by = _future_invest_steps(
            invest_store,
            iban,
            proj_start,
            proj_end,
            latest.booked,
        )
        if len(bx) >= 2:
            fig.add_trace(
                go.Scatter(
                    x=bx,
                    y=by,
                    mode="lines",
                    name="Planned invests (from today)",
                    line=dict(width=2, dash="dash", color="#ff7f0e"),
                    line_shape="hv",
                )
            )

    fig.update_layout(
        title="Balance history",
        xaxis_title="Date",
        yaxis_title=f"Balance ({currency})",
    )
    return apply_chart_theme(fig, theme=theme)
