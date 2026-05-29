"""Per-tab Dash content builders."""

from __future__ import annotations

from fints_ledger.analyzer.tabs.balance import balance_tab_children
from fints_ledger.analyzer.tabs.invests import invests_tab_children
from fints_ledger.analyzer.tabs.transactions import transactions_tab_children

__all__ = ["balance_tab_children", "invests_tab_children", "transactions_tab_children"]
