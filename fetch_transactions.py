#!/usr/bin/env python3
"""FinTS Ledger – main entry point.

Connects to the configured bank via FinTS, fetches new transactions,
and stores them in the local SQLite archive with a CSV export.

Supports automatic retries and optional email notification on failure.

Usage:
    BANKING_MASTER_KEY="secret" python fetch_transactions.py
    BANKING_MASTER_KEY="secret" python fetch_transactions.py --config path/to/config.yaml
    BANKING_MASTER_KEY="secret" python fetch_transactions.py --demo
"""

from __future__ import annotations

import argparse
import logging
import logging.handlers
import sys
import time
import traceback
from datetime import date, datetime, timedelta
from pathlib import Path

from modules.config import AppConfig, load_config, get_demo_config
from modules.credential_store import load_credentials
from modules.banking_client import fetch_transactions
from modules.database import TransactionDB
from modules.notification import send_failure_notification, send_test_notification

logger = logging.getLogger("fints_ledger")

_BASE_DIR = Path(__file__).resolve().parent


def setup_logging(cfg: AppConfig) -> None:
    log_cfg = cfg.logging
    root = logging.getLogger()
    root.setLevel(getattr(logging, log_cfg.level.upper(), logging.INFO))

    fmt = logging.Formatter(
        "%(asctime)s [%(levelname)-8s] %(name)s: %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    console = logging.StreamHandler(sys.stdout)
    console.setFormatter(fmt)
    root.addHandler(console)

    log_cfg.file.parent.mkdir(parents=True, exist_ok=True)
    file_handler = logging.handlers.RotatingFileHandler(
        str(log_cfg.file),
        maxBytes=log_cfg.max_bytes,
        backupCount=log_cfg.backup_count,
        encoding="utf-8",
    )
    file_handler.setFormatter(fmt)
    root.addHandler(file_handler)


def run_once(cfg: AppConfig) -> None:
    """Execute a single fetch-and-archive cycle."""

    if cfg.demo_mode:
        username = "demo"
        pin = "demo"
        logger.info("Running in DEMO mode (synthetic transactions).")
    else:
        creds = load_credentials(cfg.credential_file)
        username = creds["username"]
        pin = creds["pin"]

    db = TransactionDB(cfg.archive.database)
    try:
        db.backup()

        all_transactions = fetch_transactions(
            cfg,
            username,
            pin,
            start_date=_determine_start_date(cfg, db),
        )

        total_fetched = 0
        total_new = 0

        for iban, txns in all_transactions.items():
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

        db.export_csv(cfg.archive.csv_export)
        logger.info(
            "Fetch complete: %d transaction(s) received, %d new.",
            total_fetched,
            total_new,
        )
    finally:
        db.close()


def _determine_start_date(cfg: AppConfig, db: TransactionDB):
    """Find the earliest useful start date across all configured accounts."""
    earliest = None
    for acct in cfg.accounts:
        d = db.get_latest_booking_date(acct.iban)
        if d is not None:
            if earliest is None or d < earliest:
                earliest = d
    if cfg.demo_mode and earliest is None:
        return None
    return earliest


def _determine_start_date_for_account(cfg: AppConfig, db: TransactionDB, iban: str):
    """Return the latest booking date for a single account (for logging)."""
    return db.get_latest_booking_date(iban)


def run_with_retry(cfg: AppConfig) -> None:
    """Run ``run_once`` with the configured retry logic."""
    max_attempts = cfg.retry.max_attempts
    delay_seconds = cfg.retry.delay_minutes * 60
    attempts: list[dict] = []
    last_error: Exception | None = None

    for attempt in range(1, max_attempts + 1):
        ts = datetime.now().isoformat(timespec="seconds")
        try:
            logger.info("Attempt %d/%d ...", attempt, max_attempts)
            run_once(cfg)
            logger.info("Attempt %d/%d succeeded.", attempt, max_attempts)
            return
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

    try:
        send_failure_notification(cfg.notification, attempts, last_error)
    except Exception:
        logger.exception("Failed to send failure notification email.")

    sys.exit(1)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="FinTS Ledger: fetch and archive banking transactions via FinTS."
    )
    parser.add_argument(
        "-c",
        "--config",
        default=str(_BASE_DIR / "config.yaml"),
        help="Path to YAML configuration file (default: config.yaml)",
    )
    parser.add_argument(
        "--demo",
        action="store_true",
        help="Force demo mode (overrides config file setting)",
    )
    parser.add_argument(
        "--notification-test",
        action="store_true",
        help="Send a test email to verify SMTP notification setup, then exit",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()

    if args.demo:
        cfg = get_demo_config()
    else:
        cfg = load_config(args.config)

    setup_logging(cfg)

    if args.notification_test:
        logger.info("Sending test notification ...")
        if send_test_notification(cfg.notification):
            logger.info("Test notification sent successfully.")
        else:
            logger.error("Test notification failed – check SMTP settings and logs.")
            sys.exit(1)
        return

    logger.info("FinTS Ledger starting.")
    logger.info(
        "Mode: %s | Accounts: %d | DB: %s",
        "DEMO" if cfg.demo_mode else "PRODUCTION",
        len(cfg.accounts),
        cfg.archive.database,
    )

    run_with_retry(cfg)


if __name__ == "__main__":
    main()
