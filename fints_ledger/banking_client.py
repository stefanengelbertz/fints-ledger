"""FinTS Ledger – FinTS client wrapper for fetching bank transactions.

Handles connection setup, account discovery, TAN handling, and conversion
of raw mt940 transaction objects into our internal
:class:`fints_ledger.database.Transaction` dataclass.

The :func:`_generate_demo_transactions_for_account` helper is retained for
the unit tests; the running application never invokes it.
"""

from __future__ import annotations

import logging
import random
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import Decimal
from typing import Any

from .config import AppConfig
from .database import BalanceAnchor, Transaction

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class FetchResult:
    """Outcome of a fetch cycle: per-account transactions and balance anchors.

    ``anchors`` only contains entries for accounts where the bank delivered a
    booked balance (HKSAL/HISAL); accounts that don't expose this segment are
    silently omitted so the rest of the pipeline keeps working.
    """

    transactions: dict[str, list[Transaction]] = field(default_factory=dict)
    anchors: dict[str, BalanceAnchor] = field(default_factory=dict)


_DEMO_COUNTERPARTIES = [
    ("Stadtwerke Musterstadt", "DE12500105170648489890", "Monthly electricity"),
    ("Rewe Markt GmbH", "DE27100777770209299700", "Groceries"),
    ("Amazon EU S.a.r.l.", "LU92000019400644750000", "Order 302-1234567-8901234"),
    ("Employer GmbH", "DE88500105175469132584", "Salary June"),
    ("Allianz Versicherungs-AG", "DE23100500006013456789", "Insurance premium"),
    ("Deutsche Telekom AG", "DE85500105171345679012", "Mobile plan"),
    ("Landlord Mueller", "DE71500105174518796342", "Rent apartment"),
    ("Netflix International", "NL35SNSB0926022095", "Monthly subscription"),
    ("ADAC e.V.", "DE82700500000001234567", "Membership 2026"),
    ("Tax Office", "DE47500500000123456789", "Income tax prepayment Q2"),
]


def _generate_demo_transactions_for_account(
    account_iban: str,
    start_date: date | None,
    rng_seed: int,
) -> list[Transaction]:
    """Create realistic-looking synthetic transactions for one IBAN."""
    rng = random.Random(rng_seed)
    today = date.today()
    begin = start_date or (today - timedelta(days=90))
    txns: list[Transaction] = []

    current = begin
    while current <= today:
        n_daily = rng.randint(0, 3)
        for _ in range(n_daily):
            name, iban, base_purpose = rng.choice(_DEMO_COUNTERPARTIES)
            is_income = name == "Employer GmbH"
            if is_income:
                amount = Decimal(str(round(rng.uniform(2800, 3500), 2)))
            else:
                amount = Decimal(str(round(-rng.uniform(5, 500), 2)))

            txns.append(
                Transaction(
                    account_iban=account_iban,
                    booking_date=current,
                    value_date=current,
                    amount=amount,
                    currency="EUR",
                    purpose=f"{base_purpose} {current.strftime('%m/%Y')}",
                    booking_text="Salary" if is_income else "Direct Debit",
                    applicant_name=name,
                    applicant_iban=iban,
                    applicant_bic="",
                    end_to_end_ref=f"DEMO-{current.isoformat()}-{rng.randint(1000, 9999)}",
                    raw_data={"demo": True},
                )
            )
        current += timedelta(days=1)

    return txns


def _handle_tan(client: Any, response: Any) -> Any:
    """Respond to a TAN challenge via an interactive prompt.

    Only useful for manual runs; many banks do not require a TAN for
    read-only operations, so a background fetch typically never reaches
    this branch.
    """
    logger.warning("TAN required – interactive input needed.")
    print(f"TAN challenge: {response.challenge}")
    tan = input("Please enter TAN: ")
    return client.send_tan(response, tan)


def _mt940_to_transaction(account_iban: str, txn: Any) -> Transaction:
    """Convert an mt940 ``Transaction`` object to our internal dataclass."""
    data = txn.data

    amount_obj = data.get("amount")
    if amount_obj is not None:
        amount = Decimal(str(amount_obj.amount))
        currency = amount_obj.currency or "EUR"
    else:
        amount = Decimal("0")
        currency = "EUR"

    booking_date = data.get("date")
    if booking_date and not isinstance(booking_date, date):
        booking_date = date.fromisoformat(str(booking_date))

    value_date = data.get("entry_date")
    if value_date and not isinstance(value_date, date):
        value_date = date.fromisoformat(str(value_date))

    purpose = data.get("purpose", "") or ""
    booking_text = data.get("posting_text", "") or ""
    applicant_name = data.get("applicant_name", "") or ""
    applicant_iban = data.get("applicant_iban", "") or ""
    applicant_bic = data.get("applicant_bin", "") or data.get("applicant_bic", "") or ""
    end_to_end_ref = data.get("end_to_end_reference", "") or ""

    raw: dict[str, Any] = {}
    for key, value in data.items():
        try:
            raw[key] = str(value) if value is not None else None
        except Exception:
            raw[key] = repr(value)

    return Transaction(
        account_iban=account_iban,
        booking_date=booking_date,
        value_date=value_date,
        amount=amount,
        currency=currency,
        purpose=purpose,
        booking_text=booking_text,
        applicant_name=applicant_name,
        applicant_iban=applicant_iban,
        applicant_bic=applicant_bic,
        end_to_end_ref=end_to_end_ref,
        raw_data=raw,
    )


def _balance_response_to_anchor(
    account_iban: str,
    raw_balance: Any,
    *,
    fallback_date: date,
) -> BalanceAnchor | None:
    """Convert a python-fints balance response into a :class:`BalanceAnchor`.

    Returns ``None`` if the response cannot be parsed (e.g. the bank omitted
    the amount). All exceptions are caught by the caller, which logs a warning
    and continues without an anchor for this account.
    """
    amount_obj = getattr(raw_balance, "amount", None)
    if amount_obj is None:
        logger.warning("Balance response for %s has no amount field.", account_iban)
        return None

    if hasattr(amount_obj, "amount"):
        booked = Decimal(str(amount_obj.amount))
        currency = getattr(amount_obj, "currency", None) or "EUR"
    else:
        booked = Decimal(str(amount_obj))
        currency = getattr(raw_balance, "currency", None) or "EUR"

    if str(getattr(raw_balance, "status", "C")).upper() == "D":
        booked = -booked

    bdate = getattr(raw_balance, "date", None)
    if bdate is not None and not isinstance(bdate, date):
        try:
            bdate = date.fromisoformat(str(bdate))
        except ValueError:
            bdate = None
    if bdate is None:
        bdate = fallback_date

    return BalanceAnchor(
        account_iban=account_iban,
        anchor_date=bdate,
        booked=booked,
        currency=currency,
        source="fints_hksal",
    )


def fetch_transactions(
    cfg: AppConfig,
    username: str,
    pin: str,
    *,
    start_date: date | None = None,
) -> FetchResult:
    """Connect to the real bank via FinTS and fetch transactions + balance."""
    from fints.client import FinTS3PinTanClient, NeedTANResponse
    from fints.models import SEPAAccount
    from fints.utils import minimal_interactive_cli_bootstrap

    fints_cfg = cfg.fints
    end = date.today()

    logger.info(
        "Connecting to FinTS server %s (BLZ %s) ...",
        fints_cfg.endpoint,
        fints_cfg.blz,
    )

    client = FinTS3PinTanClient(
        fints_cfg.blz,
        username,
        pin,
        fints_cfg.endpoint,
        product_id=fints_cfg.product_id,
    )

    minimal_interactive_cli_bootstrap(client)

    configured_ibans = {a.iban for a in cfg.accounts}
    txns_by_iban: dict[str, list[Transaction]] = {}
    anchors_by_iban: dict[str, BalanceAnchor] = {}

    with client:
        if client.init_tan_response:
            resp = client.init_tan_response
            while isinstance(resp, NeedTANResponse):
                resp = _handle_tan(client, resp)

        sepa_accounts: list[SEPAAccount] = client.get_sepa_accounts()
        if isinstance(sepa_accounts, NeedTANResponse):
            sepa_accounts = _handle_tan(client, sepa_accounts)

        logger.info(
            "Bank returned %d account(s): %s",
            len(sepa_accounts),
            ", ".join(a.iban for a in sepa_accounts),
        )

        for sepa_account in sepa_accounts:
            iban = sepa_account.iban

            if iban not in configured_ibans:
                logger.debug("Skipping account %s (not in configuration).", iban)
                continue

            logger.info(
                "Fetching transactions for %s (from %s to %s) ...",
                iban,
                start_date or "earliest available",
                end,
            )

            raw_txns = client.get_transactions(
                sepa_account,
                start_date=start_date,
                end_date=end,
            )

            if isinstance(raw_txns, NeedTANResponse):
                raw_txns = _handle_tan(client, raw_txns)

            transactions = [_mt940_to_transaction(iban, t) for t in raw_txns]
            txns_by_iban[iban] = transactions
            logger.info("Received %d transaction(s) for %s.", len(transactions), iban)

            # Booked balance via HKSAL/HISAL. Best-effort: skip silently if
            # the bank doesn't support the segment so transaction archival
            # still succeeds.
            try:
                raw_balance = client.get_balance(sepa_account)
                if isinstance(raw_balance, NeedTANResponse):
                    raw_balance = _handle_tan(client, raw_balance)
                anchor = _balance_response_to_anchor(iban, raw_balance, fallback_date=end)
            except NotImplementedError:
                logger.info("Bank does not support HKSAL for %s – skipping anchor.", iban)
                anchor = None
            except Exception:
                logger.warning(
                    "Failed to fetch booked balance for %s – skipping anchor.",
                    iban,
                    exc_info=True,
                )
                anchor = None

            if anchor is not None:
                anchors_by_iban[iban] = anchor
                logger.info(
                    "Anchor for %s on %s: %s %s",
                    iban,
                    anchor.anchor_date.isoformat(),
                    anchor.booked,
                    anchor.currency,
                )

    return FetchResult(transactions=txns_by_iban, anchors=anchors_by_iban)
