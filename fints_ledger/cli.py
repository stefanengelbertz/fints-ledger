"""FinTS Ledger – CLI entry point.

Connects to the configured bank via FinTS, fetches new transactions,
and stores them in the local SQLite archive with a CSV export.

Supports automatic retries and optional email notification on failure.

Invoke either via the installed console script ``fints-ledger`` or via the
legacy root script ``python fints-ledger.py`` — both call :func:`main`.
"""

from __future__ import annotations

import argparse
import logging
import logging.handlers
import os
import sys
import time
import traceback
from datetime import date, datetime
from pathlib import Path

from fints_ledger.banking_client import fetch_transactions as fetch_from_bank
from fints_ledger.config import AppConfig, get_demo_config, load_config
from fints_ledger.credential_store import load_credentials
from fints_ledger.database import TransactionDB
from fints_ledger.notification import send_failure_notification, send_test_notification

logger = logging.getLogger("fints_ledger")


def _base_dir() -> Path:
    """Project base directory for default file locations.

    Resolution order:

    1. Explicit override via ``FINTS_LEDGER_HOME`` environment variable.
    2. Current working directory (standard CLI behavior).
    """
    override = os.environ.get("FINTS_LEDGER_HOME")
    if override:
        return Path(override).expanduser().resolve()
    return Path.cwd().resolve()


def _rerun_with_console_python_on_windows() -> None:
    """If the shell started this script with ``pythonw.exe``, stdout/stderr have no console.

    Re-exec with ``python.exe`` beside the same install so CLI output (e.g. help) is visible.
    """
    if sys.platform != "win32":
        return
    exe = Path(sys.executable)
    if exe.name.lower() != "pythonw.exe":
        return
    console = exe.with_name("python.exe")
    if not console.is_file():
        return
    try:
        os.execv(str(console), [str(console), *sys.argv])
    except OSError:
        return


def _collect_drop_data_targets(base_dir: Path) -> list[Path]:
    """Files to remove: under ``var/data/`` matching ``invests*`` or ``*transactions*``, plus ``var/logs/banking.log``."""
    data_dir = (base_dir / "var" / "data").resolve()
    logs_dir = (base_dir / "var" / "logs").resolve()
    candidates: list[Path] = []

    if data_dir.is_dir():
        for p in sorted(data_dir.iterdir()):
            if not p.is_file():
                continue
            name = p.name
            if name.startswith("invests") or "transactions" in name:
                candidates.append(p)

    banking_log = logs_dir / "banking.log"
    if banking_log.is_file():
        candidates.append(banking_log)

    return candidates


def _prompt_drop_data_confirmation(paths: list[Path]) -> bool:
    """Explain and ask for Y/N (yes/no). Returns True if the user confirms deletion."""
    print(
        "You are about to permanently delete local FinTS Ledger data:\n"
        '  - In var/data/: any file whose name starts with "invests" or contains "transactions" '
        "(e.g. transactions.db, invests.db, CSV exports, backups).\n"
        "  - var/logs/banking.log (if present).\n"
        "This cannot be undone.\n"
    )
    print("The following file(s) would be removed:")
    for p in paths:
        print(f"  {p}")
    print()
    while True:
        answer = input("Type Y to confirm or N to cancel: ").strip().upper()
        if answer == "Y":
            return True
        if answer == "N":
            return False
        print("Please enter Y (yes) or N (no).")


def run_drop_data(base_dir: Path) -> None:
    """Delete matched archive/log files after interactive confirmation."""
    paths = _collect_drop_data_targets(base_dir)
    if not paths:
        print("Nothing to delete: no matching files under var/data/ and no var/logs/banking.log.")
        return
    if not _prompt_drop_data_confirmation(paths):
        print("Cancelled - no files were deleted.")
        return

    errors: list[str] = []
    for p in paths:
        try:
            p.unlink()
            print(f"Deleted: {p}")
        except OSError as exc:
            errors.append(f"{p}: {exc}")

    if errors:
        for line in errors:
            print(f"Error: {line}", file=sys.stderr)
        sys.exit(1)
    print("Done.")


def _config_for_analyze(config_path: str) -> tuple[AppConfig, bool]:
    """Load ``config.yaml`` for archive paths; if missing, use built-in demo paths (same DB defaults).

    Returns ``(config, config_file_was_missing)``.
    """
    p = Path(config_path)
    if p.is_file():
        return load_config(p), False
    return get_demo_config(), True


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


def build_parser(base_dir: Path) -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="fints-ledger",
        description="FinTS Ledger: fetch and archive banking transactions via FinTS.",
    )
    parser.add_argument(
        "-c",
        "--config",
        default=str(base_dir / "config.yaml"),
        help="Path to YAML configuration file (default: config.yaml)",
    )
    fetch_group = parser.add_mutually_exclusive_group()
    fetch_group.add_argument(
        "--fetch-data",
        action="store_true",
        help="Fetch from the bank using config (live FinTS; mutually exclusive with --fetch-demo-data).",
    )
    fetch_group.add_argument(
        "--fetch-demo-data",
        action="store_true",
        help="Offline demo: generate synthetic transactions (no FinTS connection).",
    )
    parser.add_argument(
        "--notification-test",
        action="store_true",
        help="Send a test email to verify SMTP notification setup, then exit",
    )
    parser.add_argument(
        "--analyze",
        action="store_true",
        help=(
            "Open the Transaction Analyser on the existing archive only "
            "(install: pip install -e .[analyzer]). "
            "Do not combine with --fetch-data or --fetch-demo-data."
        ),
    )
    parser.add_argument(
        "--drop-data",
        action="store_true",
        help=(
            "Interactively delete local data files under var/data/ (names starting with "
            '"invests" or containing "transactions") and var/logs/banking.log. '
            "Do not combine with other options."
        ),
    )
    return parser


def parse_args(base_dir: Path) -> argparse.Namespace:
    parser = build_parser(base_dir)
    # Treat as "no arguments" only when there is nothing after the script name (Windows
    # launchers occasionally append empty argv slots).
    if not any(sys.argv[1:]):
        parser.print_help()
        sys.exit(0)
    return parser.parse_args()


def main() -> None:
    _rerun_with_console_python_on_windows()
    base_dir = _base_dir()
    args = parse_args(base_dir)

    if args.drop_data:
        if args.fetch_data or args.fetch_demo_data or args.analyze or args.notification_test:
            sys.stderr.write(
                "fints-ledger: error: --drop-data cannot be combined with "
                "--fetch-data, --fetch-demo-data, --analyze, or --notification-test.\n"
            )
            sys.exit(2)
        run_drop_data(base_dir)
        return

    if args.analyze and (args.fetch_data or args.fetch_demo_data):
        sys.stderr.write(
            "fints-ledger: error: --analyze cannot be combined with --fetch-data or "
            "--fetch-demo-data.\n"
            "Populate the archive first, then run: fints-ledger --analyze\n"
        )
        sys.exit(2)

    if args.analyze:
        cfg, config_missing = _config_for_analyze(args.config)
        setup_logging(cfg)
        if config_missing:
            logger.warning(
                "Config file not found (%s) — using built-in default paths for the analyser.",
                Path(args.config),
            )
        try:
            from fints_ledger.analyzer.main import run_analyzer
        except ImportError as exc:
            logger.error(
                "Transaction Analyser is not available (%s). Install optional "
                "dependencies with: pip install -e .[analyzer]",
                exc,
            )
            sys.exit(1)
        run_analyzer(cfg)
        return

    if args.fetch_demo_data:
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
