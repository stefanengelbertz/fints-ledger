"""Plotly figure builders for the Transaction Analyser.

All functions here are pure: they read from the provided data stores but do
not mutate them, and they return ready-to-render ``plotly.graph_objects``
figures.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import plotly.graph_objects as go

from fints_ledger.analyzer.data_access import TransactionReader
from fints_ledger.analyzer.invest_store import InvestStore
from fints_ledger.database import BalanceAnchor


def apply_chart_theme(fig: go.Figure, *, height: int = 420) -> go.Figure:
    """Apply the shared chart theme (fonts, margins, legend, bg) to *fig*."""
    fig.update_layout(
        template="plotly_white",
        height=height,
        font=dict(
            family="system-ui, -apple-system, 'Segoe UI', Roboto, 'Helvetica Neue', sans-serif",
            size=12,
        ),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="#fafafa",
        margin=dict(l=48, r=24, t=56, b=48),
        hovermode="x unified",
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
    )
    return fig


def empty_figure(message: str) -> go.Figure:
    """Return a placeholder figure carrying *message* as title."""
    fig = go.Figure()
    fig.update_layout(
        title=message,
        xaxis_title="Date",
        yaxis_title="Balance",
    )
    return apply_chart_theme(fig)


def _combined_balance_events(
    reader: TransactionReader,
    invest_store: InvestStore,
    iban: str,
    *,
    include_invests: bool,
) -> list[tuple[date, Decimal, str]]:
    """Sorted (date, delta, kind) with kind in ``('txn','inv')``."""
    events: list[tuple[date, Decimal, str]] = []
    for t in reader.get_transactions(iban, None, None):
        events.append(
            (
                date.fromisoformat(t["booking_date"]),
                Decimal(t["amount"]),
                "txn",
            )
        )
    if include_invests:
        today = date.today()
        for inv in invest_store.list_for_account(iban, include_inactive=False):
            inv_date = date.fromisoformat(inv["date"])
            # Planned invests are projections only; ignore entries in the past.
            if inv_date < today:
                continue
            events.append(
                (
                    inv_date,
                    -Decimal(inv["amount"]),
                    "inv",
                )
            )
    events.sort(key=lambda x: (x[0], 0 if x[2] == "txn" else 1))
    return events


def _anchor_offset(
    events: list[tuple[date, Decimal, str]],
    anchor: BalanceAnchor | None,
) -> Decimal:
    """Offset to add to a relative cumulative series so it passes through *anchor*.

    The booked balance reported by FinTS reflects all transactions with
    ``booking_date <= anchor.anchor_date``. We sum the deltas of those events
    and return ``anchor.booked - that_sum``; adding the offset to every point
    pins the series to the absolute balance reported by the bank.

    Returns ``Decimal("0")`` if no anchor is provided – the caller falls back
    to the historical "relative" rendering.
    """
    if anchor is None:
        return Decimal("0")
    cumulative_at_anchor = Decimal("0")
    for d, amt, kind in events:
        if kind != "txn":
            continue
        if d <= anchor.anchor_date:
            cumulative_at_anchor += amt
    return anchor.booked - cumulative_at_anchor


def _series_for_window(
    events: list[tuple[date, Decimal, str]],
    date_from: date | None,
    date_to: date | None,
    *,
    offset: Decimal = Decimal("0"),
) -> tuple[list[date], list[float], Decimal]:
    """Return x dates, y balances for events inside the window, with pre-window baseline.

    ``offset`` shifts the entire series (baseline + every point) by a constant,
    used for absolute-balance rendering when an anchor is available.
    """
    baseline = offset
    if date_from is not None:
        for d, amt, _ in events:
            if d < date_from:
                baseline += amt

    xs: list[date] = []
    ys: list[float] = []
    running = baseline
    if date_from is not None:
        xs.append(date_from)
        ys.append(float(running))

    for d, amt, _ in events:
        if date_from is not None and d < date_from:
            continue
        if date_to is not None and d > date_to:
            continue
        running += amt
        xs.append(d)
        ys.append(float(running))

    if len(xs) == 1 and date_from is not None and date_to is not None and date_to > date_from:
        xs.append(date_to)
        ys.append(ys[0])

    return xs, ys, running


def build_balance_figure(
    reader: TransactionReader,
    invest_store: InvestStore,
    iban: str | None,
    date_from: date | None,
    date_to: date | None,
    *,
    anchor: BalanceAnchor | None = None,
) -> go.Figure:
    """Build the account-balance-over-time chart with a 'booked' and 'with planned' trace.

    When *anchor* is supplied, both traces are shifted so that the booked
    series passes exactly through ``anchor.booked`` on ``anchor.anchor_date``
    – producing an absolute balance curve. Without an anchor, the chart
    falls back to a relative cumulative rendering anchored at zero.
    """
    if not iban or not reader.is_available():
        return empty_figure("No data to display.")

    events_txn = _combined_balance_events(reader, invest_store, iban, include_invests=False)
    if not events_txn:
        return empty_figure("No transactions for this account.")

    offset = _anchor_offset(events_txn, anchor)

    x1, y1, _ = _series_for_window(events_txn, date_from, date_to, offset=offset)
    if not x1:
        return empty_figure("No transactions in the selected date range.")

    events_both = _combined_balance_events(reader, invest_store, iban, include_invests=True)
    x2, y2, _ = _series_for_window(events_both, date_from, date_to, offset=offset)
    if not x2:
        return empty_figure("No transactions in the selected date range.")

    fig = go.Figure()
    fig.add_trace(
        go.Scatter(
            x=x1,
            y=y1,
            mode="lines+markers",
            name="Booked balance",
            line=dict(width=2),
        )
    )
    fig.add_trace(
        go.Scatter(
            x=x2,
            y=y2,
            mode="lines+markers",
            name="Including planned invests",
            line=dict(width=2, dash="dash"),
        )
    )

    if anchor is not None:
        fig.add_trace(
            go.Scatter(
                x=[anchor.anchor_date],
                y=[float(anchor.booked)],
                mode="markers",
                name=f"Anchor ({anchor.source})",
                marker=dict(size=10, symbol="diamond", color="#d62728"),
                hovertemplate=(
                    "Anchor "
                    + anchor.anchor_date.isoformat()
                    + "<br>Booked: %{y:.2f} "
                    + anchor.currency
                    + "<extra></extra>"
                ),
            )
        )

    title = "Account balance over time"
    yaxis = (
        f"Balance ({anchor.currency})"
        if anchor is not None
        else "Balance (relative – no bank anchor available)"
    )
    fig.update_layout(title=title, xaxis_title="Date", yaxis_title=yaxis)
    return apply_chart_theme(fig)
