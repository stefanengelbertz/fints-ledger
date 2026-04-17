"""Load and validate the YAML configuration file for FinTS Ledger.

Provides ``load_config`` which returns a validated ``AppConfig`` dataclass and
``get_demo_config`` which returns settings for offline demo mode.
"""

from __future__ import annotations

import logging
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

logger = logging.getLogger(__name__)

_BASE_DIR = Path(__file__).resolve().parent.parent


@dataclass
class AccountConfig:
    iban: str
    label: str = ""


@dataclass
class FinTSConfig:
    blz: str
    endpoint: str
    product_id: str


@dataclass
class ArchiveConfig:
    database: Path
    csv_export: Path


@dataclass
class AnalyzerConfig:
    """Settings for the optional Transaction Analyser (Dash web UI)."""

    host: str = "127.0.0.1"
    port: int = 8050
    invests_database: Path = field(default_factory=lambda: _BASE_DIR / "var" / "data" / "invests.db")


@dataclass
class LoggingConfig:
    level: str = "INFO"
    file: Path = field(default_factory=lambda: _BASE_DIR / "var" / "logs" / "banking.log")
    max_bytes: int = 5_242_880
    backup_count: int = 3


@dataclass
class RetryConfig:
    max_attempts: int = 3
    delay_minutes: int = 15


@dataclass
class NotificationConfig:
    enabled: bool = False
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_use_tls: bool = True
    smtp_username: str = ""
    smtp_password_env: str = "BANKING_SMTP_PASSWORD"
    from_address: str = ""
    to_addresses: list[str] = field(default_factory=list)
    subject_prefix: str = "[FinTS Ledger]"


@dataclass
class AppConfig:
    fints: FinTSConfig
    accounts: list[AccountConfig]
    archive: ArchiveConfig
    logging: LoggingConfig
    retry: RetryConfig
    notification: NotificationConfig
    analyzer: AnalyzerConfig = field(default_factory=AnalyzerConfig)
    demo_mode: bool = False
    credential_file: Path = field(default_factory=lambda: _BASE_DIR / "var" / "credentials.enc")


def _resolve_path(raw: str) -> Path:
    """Resolve a path relative to the project base directory."""
    p = Path(raw)
    if not p.is_absolute():
        p = _BASE_DIR / p
    return p


def _parse_accounts(raw: list[dict[str, Any]]) -> list[AccountConfig]:
    accounts: list[AccountConfig] = []
    for entry in raw:
        iban = entry.get("iban", "").strip()
        if not iban:
            raise ValueError("Each account entry must have a non-empty 'iban' field.")
        accounts.append(AccountConfig(iban=iban, label=entry.get("label", "")))
    return accounts


def load_config(path: str | Path | None = None) -> AppConfig:
    """Load configuration from *path* (defaults to ``config.yaml`` next to this file)."""
    if path is None:
        path = _BASE_DIR / "config.yaml"
    path = Path(path)

    if not path.exists():
        logger.error("Configuration file not found: %s", path)
        sys.exit(1)

    with open(path, encoding="utf-8") as fh:
        raw: dict[str, Any] = yaml.safe_load(fh)

    if not isinstance(raw, dict):
        raise ValueError(f"Invalid config file – expected a YAML mapping, got {type(raw).__name__}.")

    fints_raw = raw.get("fints", {})
    for key in ("blz", "endpoint", "product_id"):
        if not fints_raw.get(key):
            raise ValueError(f"Missing required fints config key: '{key}'")

    fints = FinTSConfig(
        blz=str(fints_raw["blz"]),
        endpoint=fints_raw["endpoint"],
        product_id=fints_raw["product_id"],
    )

    accounts_raw = raw.get("accounts", [])
    if not accounts_raw:
        raise ValueError("At least one account must be configured under 'accounts'.")
    accounts = _parse_accounts(accounts_raw)

    archive_raw = raw.get("archive", {})
    archive = ArchiveConfig(
        database=_resolve_path(archive_raw.get("database", "var/data/transactions.db")),
        csv_export=_resolve_path(archive_raw.get("csv_export", "var/data/transactions.csv")),
    )

    log_raw = raw.get("logging", {})
    log_cfg = LoggingConfig(
        level=log_raw.get("level", "INFO"),
        file=_resolve_path(log_raw.get("file", "var/logs/banking.log")),
        max_bytes=int(log_raw.get("max_bytes", 5_242_880)),
        backup_count=int(log_raw.get("backup_count", 3)),
    )

    retry_raw = raw.get("retry", {})
    retry = RetryConfig(
        max_attempts=int(retry_raw.get("max_attempts", 3)),
        delay_minutes=int(retry_raw.get("delay_minutes", 15)),
    )

    notif_raw = raw.get("notification", {})
    notification = NotificationConfig(
        enabled=bool(notif_raw.get("enabled", False)),
        smtp_host=notif_raw.get("smtp_host", ""),
        smtp_port=int(notif_raw.get("smtp_port", 587)),
        smtp_use_tls=bool(notif_raw.get("smtp_use_tls", True)),
        smtp_username=notif_raw.get("smtp_username", ""),
        smtp_password_env=notif_raw.get("smtp_password_env", "BANKING_SMTP_PASSWORD"),
        from_address=notif_raw.get("from_address", ""),
        to_addresses=notif_raw.get("to_addresses", []),
        subject_prefix=notif_raw.get("subject_prefix", "[FinTS Ledger]"),
    )

    analyzer_raw = raw.get("analyzer", {}) or {}
    analyzer = AnalyzerConfig(
        host=str(analyzer_raw.get("host", "127.0.0.1")),
        port=int(analyzer_raw.get("port", 8050)),
        invests_database=_resolve_path(analyzer_raw.get("invests_database", "var/data/invests.db")),
    )

    return AppConfig(
        fints=fints,
        accounts=accounts,
        archive=archive,
        logging=log_cfg,
        retry=retry,
        notification=notification,
        analyzer=analyzer,
        credential_file=_resolve_path(raw.get("credential_file", "var/credentials.enc")),
    )


def get_demo_config() -> AppConfig:
    """Return an ``AppConfig`` pre-filled for offline demo mode.

    Demo mode generates synthetic transactions locally, so no real bank
    connection or FinTS Product-ID is required.
    """
    return AppConfig(
        fints=FinTSConfig(blz="00000000", endpoint="n/a", product_id="n/a"),
        accounts=[
            AccountConfig(iban="DE89370400440532013000", label="Demo checking"),
            AccountConfig(iban="DE44500105176123456789", label="Demo savings"),
        ],
        archive=ArchiveConfig(
            database=_resolve_path("var/data/transactions.db"),
            csv_export=_resolve_path("var/data/transactions.csv"),
        ),
        logging=LoggingConfig(level="DEBUG"),
        retry=RetryConfig(max_attempts=1, delay_minutes=0),
        notification=NotificationConfig(),
        analyzer=AnalyzerConfig(
            invests_database=_resolve_path("var/data/invests.db"),
        ),
        demo_mode=True,
    )
