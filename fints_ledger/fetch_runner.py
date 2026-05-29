"""Single fetch cycle and retry wrapper (used by CLI legacy and web scheduler)."""

from __future__ import annotations

import logging
import sys
import time
import traceback
from datetime import date, datetime

from fints_ledger.banking_client import fetch_transactions as fetch_from_bank
from fints_ledger.config import AppConfig
from fints_ledger.credential_store import load_credentials
from fints_ledger.database import TransactionDB
from fints_ledger.notification import send_failure_notification

logger = logging.getLogger("fints_ledger.fetch_runner")


def _determine_start_date(cfg: AppConfig, db: TransactionDB) -> date | None:
    """Find the earliest useful start date across all configured accounts."""
    earliest = None
    for acct in cfg.accounts:
        d = db.get_latest_booking_date(acct.iban)
        if d is not None:
            if earliest is None or d < earliest:
                earliest = d
    return earliest


def _determine_start_date_for_account(_cfg: AppConfig, db: TransactionDB, iban: str) -> date | None:
    """Return the latest booking date for a single account (for logging)."""
    return db.get_latest_booking_date(iban)


def run_once(cfg: AppConfig, *, master_key: str | None) -> bool:
    """Execute a single fetch-and-archive cycle.

    Returns ``False`` if *master_key* is unset (locked). Returns ``True`` after a successful run.
    """
    if master_key is None:
        logger.warning("Fetch skipped: master key not available (locked).")
        return False

    creds = load_credentials(cfg.credential_file, master_key=master_key)
    username = creds["username"]
    pin = creds["pin"]

    db = TransactionDB(cfg.archive.database)
    try:
        db.backup()

        result = fetch_from_bank(
            cfg,
            username,
            pin,
            start_date=_determine_start_date(cfg, db),
        )

        total_fetched = 0
        total_new = 0

        for iban, txns in result.transactions.items():
            fetched, new = db.insert_transactions(txns)
            total_fetched += fetched
            total_new += new

            start = _determine_start_date_for_account(cfg, db, iban)
            db.log_fetch(
                account_iban=iban,
                from_date=start,
                to_date=date.today(),
                fetched=fetched,
                new=new,
                status="success",
            )

        for iban, anchor in result.anchors.items():
            db.insert_balance_anchor(
                account_iban=anchor.account_iban,
                anchor_date=anchor.anchor_date,
                booked=anchor.booked,
                currency=anchor.currency,
                source=anchor.source,
            )
            logger.info(
                "Stored balance anchor for %s on %s: %s %s",
                iban,
                anchor.anchor_date.isoformat(),
                anchor.booked,
                anchor.currency,
            )

        db.export_csv(cfg.archive.csv_export)
        logger.info(
            "Fetch complete: %d transaction(s) received, %d new.",
            total_fetched,
            total_new,
        )
        return True
    finally:
        db.close()


def run_with_retry(
    cfg: AppConfig,
    *,
    master_key: str | None,
    exit_on_total_failure: bool = False,
) -> bool:
    """Run ``run_once`` with retry logic. Returns ``True`` on success.

    If all attempts fail, sends failure notification when *master_key* is set
    (to decrypt SMTP password). When *exit_on_total_failure* is ``True``,
    calls ``sys.exit(1)`` after failure (legacy batch mode).
    """
    if master_key is None:
        logger.warning("Scheduled fetch skipped: locked.")
        return False

    max_attempts = cfg.retry.max_attempts
    delay_seconds = cfg.retry.delay_minutes * 60
    attempts: list[dict] = []
    last_error: Exception | None = None

    for attempt in range(1, max_attempts + 1):
        ts = datetime.now().isoformat(timespec="seconds")
        try:
            logger.info("Attempt %d/%d ...", attempt, max_attempts)
            if run_once(cfg, master_key=master_key):
                logger.info("Attempt %d/%d succeeded.", attempt, max_attempts)
                return True
        except Exception as exc:
            last_error = exc
            error_msg = f"{type(exc).__name__}: {exc}"
            attempts.append({"attempt": attempt, "timestamp": ts, "error": error_msg})
            logger.error(
                "Attempt %d/%d failed: %s",
                attempt,
                max_attempts,
                error_msg,
            )
            logger.debug(traceback.format_exc())

            if attempt < max_attempts:
                logger.info("Waiting %d minute(s) before next attempt ...", cfg.retry.delay_minutes)
                time.sleep(delay_seconds)

    logger.error("All %d attempt(s) failed.", max_attempts)

    smtp_pw: str | None = None
    if master_key is not None:
        try:
            smtp_pw = load_credentials(cfg.credential_file, master_key=master_key).get("smtp_password") or None
        except Exception:
            logger.warning("Could not load SMTP password for failure notification.")

    try:
        send_failure_notification(
            cfg.notification,
            attempts,
            last_error if last_error is not None else RuntimeError("fetch failed"),
            smtp_password=smtp_pw,
        )
    except Exception:
        logger.exception("Failed to send failure notification email.")

    if exit_on_total_failure:
        sys.exit(1)
    return False
