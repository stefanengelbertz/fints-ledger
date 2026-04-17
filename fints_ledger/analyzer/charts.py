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
        for inv in invest_store.list_for_account(iban, include_inactive=False):
            events.append(
                (
                    date.fromisoformat(inv["date"]),
                    -Decimal(inv["amount"]),
                    "inv",
                )
            )
    events.sort(key=lambda x: (x[0], 0 if x[2] == "txn" else 1))
    return events


def _series_for_window(
    events: list[tuple[date, Decimal, str]],
    date_from: date | None,
    date_to: date | None,
) -> tuple[list[date], list[float], Decimal]:
    """Return x dates, y balances for events inside the window, with pre-window baseline."""
    baseline = Decimal("0")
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
) -> go.Figure:
    """Build the account-balance-over-time chart with a 'booked' and 'with planned' trace."""
    if not iban or not reader.is_available():
        return empty_figure("No data to display.")

    events_txn = _combined_balance_events(reader, invest_store, iban, include_invests=False)
    if not events_txn:
        return empty_figure("No transactions for this account.")

    x1, y1, _ = _series_for_window(events_txn, date_from, date_to)
    if not x1:
        return empty_figure("No transactions in the selected date range.")

    events_both = _combined_balance_events(reader, invest_store, iban, include_invests=True)
    x2, y2, _ = _series_for_window(events_both, date_from, date_to)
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
    fig.update_layout(
        title="Account balance over time",
        xaxis_title="Date",
        yaxis_title="Balance (EUR / booked currency amounts summed numerically)",
    )
    return apply_chart_theme(fig)
