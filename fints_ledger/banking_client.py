"""FinTS Ledger – FinTS client wrapper for fetching bank transactions.

Handles connection setup, account discovery, TAN handling, and conversion
of raw mt940 transaction objects into our internal ``database.Transaction``
dataclass.

In demo mode, synthetic transactions are generated locally so the full
archive pipeline (database, deduplication, CSV export) can be validated
without a real bank connection.
"""

from __future__ import annotations

import logging
import random
from datetime import date, timedelta
from decimal import Decimal
from typing import Any

from .config import AppConfig
from .database import Transaction

logger = logging.getLogger(__name__)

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


def _handle_tan(client: Any, response: Any, *, demo_mode: bool = False) -> Any:
    """Respond to a TAN challenge.

    In production mode an interactive prompt is shown (only relevant when
    running manually; cron execution should not require a TAN for
    read-only operations at many banks).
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


def fetch_transactions(
    cfg: AppConfig,
    username: str,
    pin: str,
    *,
    start_date: date | None = None,
) -> dict[str, list[Transaction]]:
    """Fetch transactions – from the bank in production, synthetic in demo mode.

    Parameters
    ----------
    cfg:
        Application configuration.
    username:
        Banking username / access number.
    pin:
        Banking PIN.
    start_date:
        Earliest date to fetch. ``None`` fetches everything available.

    Returns
    -------
    dict mapping account IBAN -> list of ``Transaction`` objects.
    """
    if cfg.demo_mode:
        return _fetch_demo(cfg, start_date)
    return _fetch_live(cfg, username, pin, start_date=start_date)


def _fetch_demo(cfg: AppConfig, start_date: date | None) -> dict[str, list[Transaction]]:
    """Generate synthetic demo transactions for each account in ``cfg.accounts``."""
    logger.info("DEMO mode – generating synthetic transactions (no bank connection).")
    out: dict[str, list[Transaction]] = {}
    for i, acct in enumerate(cfg.accounts):
        # Distinct RNG streams per account (stable across runs for the same account list).
        seed = 42 + i * 95
        txns = _generate_demo_transactions_for_account(acct.iban, start_date, seed)
        out[acct.iban] = txns
        logger.info("Generated %d demo transaction(s) for %s.", len(txns), acct.iban)
    return out


def _fetch_live(
    cfg: AppConfig,
    username: str,
    pin: str,
    *,
    start_date: date | None = None,
) -> dict[str, list[Transaction]]:
    """Connect to the real bank via FinTS and fetch transactions."""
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
    results: dict[str, list[Transaction]] = {}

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
            results[iban] = transactions
            logger.info("Received %d transaction(s) for %s.", len(transactions), iban)

    return results
