"""Load and validate the YAML configuration file for FinTS Ledger.

Provides ``load_config`` which returns a validated ``AppConfig`` dataclass and
``save_config`` for persisting changes from the web UI.
"""

from __future__ import annotations

import logging
import os
import shutil
import sys
import tempfile
from dataclasses import dataclass, field, replace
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
    """Settings for the Transaction Analyser (Dash web UI)."""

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
class SyncConfig:
    """Background fetch scheduler (APScheduler in the web process)."""

    enabled: bool = False
    interval_minutes: int = 360
    jitter_seconds: int = 30
    run_on_startup: bool = False
    retry_in_schedule: bool = True


@dataclass
class NotificationConfig:
    enabled: bool = False
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_use_tls: bool = True
    smtp_username: str = ""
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
    sync: SyncConfig = field(default_factory=SyncConfig)
    credential_file: Path = field(default_factory=lambda: _BASE_DIR / "var" / "credentials.enc")


def _resolve_path(raw: str) -> Path:
    """Resolve a path relative to the project base directory."""
    p = Path(raw)
    if not p.is_absolute():
        p = _BASE_DIR / p
    return p


def _relative_to_base(p: Path) -> str:
    """Return a path string relative to project base when possible."""
    try:
        rel = p.resolve().relative_to(_BASE_DIR.resolve())
        return str(rel).replace("\\", "/")
    except ValueError:
        return str(p.resolve())


def derive_blz_from_iban(iban: str) -> str:
    """Extract German BLZ (8 digits) from a DE IBAN (positions 5–12, 1-based)."""
    s = iban.strip().upper().replace(" ", "")
    if len(s) < 12 or not s.startswith("DE"):
        raise ValueError(
            "BLZ cannot be derived: first account must use a DE IBAN, or set fints.blz explicitly in config.yaml."
        )
    blz = s[4:12]
    if not blz.isdigit() or len(blz) != 8:
        raise ValueError(f"Invalid BLZ segment in IBAN {iban!r}.")
    return blz


def _parse_accounts(raw: list[dict[str, Any]]) -> list[AccountConfig]:
    accounts: list[AccountConfig] = []
    for entry in raw:
        iban = entry.get("iban", "").strip()
        if not iban:
            raise ValueError("Each account entry must have a non-empty 'iban' field.")
        accounts.append(AccountConfig(iban=iban, label=entry.get("label", "")))
    return accounts


def load_config(path: str | Path | None = None) -> AppConfig:
    """Load configuration from *path* (defaults to ``config.yaml`` in project root)."""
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

    fints_raw = raw.get("fints", {}) or {}
    if not fints_raw.get("endpoint") or not fints_raw.get("product_id"):
        raise ValueError("Missing required fints keys: 'endpoint' and/or 'product_id'.")

    accounts_raw = raw.get("accounts", [])
    if not accounts_raw:
        raise ValueError("At least one account must be configured under 'accounts'.")
    accounts = _parse_accounts(accounts_raw)

    blz_raw = (fints_raw.get("blz") or "").strip()
    if blz_raw:
        blz = str(blz_raw)
    else:
        blz = derive_blz_from_iban(accounts[0].iban)

    fints = FinTSConfig(
        blz=blz,
        endpoint=str(fints_raw["endpoint"]),
        product_id=str(fints_raw["product_id"]),
    )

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

    notif_raw = raw.get("notification", {}) or {}
    notification = NotificationConfig(
        enabled=bool(notif_raw.get("enabled", False)),
        smtp_host=notif_raw.get("smtp_host", ""),
        smtp_port=int(notif_raw.get("smtp_port", 587)),
        smtp_use_tls=bool(notif_raw.get("smtp_use_tls", True)),
        smtp_username=notif_raw.get("smtp_username", ""),
        from_address=notif_raw.get("from_address", ""),
        to_addresses=notif_raw.get("to_addresses", []) or [],
        subject_prefix=notif_raw.get("subject_prefix", "[FinTS Ledger]"),
    )

    analyzer_raw = raw.get("analyzer", {}) or {}
    analyzer = AnalyzerConfig(
        host=str(analyzer_raw.get("host", "127.0.0.1")),
        port=int(analyzer_raw.get("port", 8050)),
        invests_database=_resolve_path(analyzer_raw.get("invests_database", "var/data/invests.db")),
    )

    sync_raw = raw.get("sync", {}) or {}
    sync = SyncConfig(
        enabled=bool(sync_raw.get("enabled", False)),
        interval_minutes=int(sync_raw.get("interval_minutes", 360)),
        jitter_seconds=int(sync_raw.get("jitter_seconds", 30)),
        run_on_startup=bool(sync_raw.get("run_on_startup", False)),
        retry_in_schedule=bool(sync_raw.get("retry_in_schedule", True)),
    )

    return AppConfig(
        fints=fints,
        accounts=accounts,
        archive=archive,
        logging=log_cfg,
        retry=retry,
        notification=notification,
        analyzer=analyzer,
        sync=sync,
        credential_file=_resolve_path(raw.get("credential_file", "var/credentials.enc")),
    )


def _app_config_to_yaml_dict(cfg: AppConfig) -> dict[str, Any]:
    """Serialize *cfg* to a YAML-friendly mapping (paths as repo-relative strings)."""
    return {
        "fints": {
            "blz": cfg.fints.blz,
            "endpoint": cfg.fints.endpoint,
            "product_id": cfg.fints.product_id,
        },
        "accounts": [{"iban": a.iban, "label": a.label} for a in cfg.accounts],
        "archive": {
            "database": _relative_to_base(cfg.archive.database),
            "csv_export": _relative_to_base(cfg.archive.csv_export),
        },
        "logging": {
            "level": cfg.logging.level,
            "file": _relative_to_base(cfg.logging.file),
            "max_bytes": cfg.logging.max_bytes,
            "backup_count": cfg.logging.backup_count,
        },
        "retry": {
            "max_attempts": cfg.retry.max_attempts,
            "delay_minutes": cfg.retry.delay_minutes,
        },
        "notification": {
            "enabled": cfg.notification.enabled,
            "smtp_host": cfg.notification.smtp_host,
            "smtp_port": cfg.notification.smtp_port,
            "smtp_use_tls": cfg.notification.smtp_use_tls,
            "smtp_username": cfg.notification.smtp_username,
            "from_address": cfg.notification.from_address,
            "to_addresses": list(cfg.notification.to_addresses),
            "subject_prefix": cfg.notification.subject_prefix,
        },
        "analyzer": {
            "host": cfg.analyzer.host,
            "port": cfg.analyzer.port,
            "invests_database": _relative_to_base(cfg.analyzer.invests_database),
        },
        "sync": {
            "enabled": cfg.sync.enabled,
            "interval_minutes": cfg.sync.interval_minutes,
            "jitter_seconds": cfg.sync.jitter_seconds,
            "run_on_startup": cfg.sync.run_on_startup,
            "retry_in_schedule": cfg.sync.retry_in_schedule,
        },
        "credential_file": _relative_to_base(cfg.credential_file),
    }


def save_config(cfg: AppConfig, path: str | Path | None = None) -> None:
    """Write *cfg* to YAML atomically; backs up the previous file to ``*.bak``."""
    if path is None:
        path = _BASE_DIR / "config.yaml"
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)

    if path.is_file():
        bak = path.with_suffix(path.suffix + ".bak")
        shutil.copy2(path, bak)

    data = _app_config_to_yaml_dict(cfg)
    tmp = path.with_suffix(path.suffix + ".tmp")
    with open(tmp, "w", encoding="utf-8") as fh:
        yaml.safe_dump(data, fh, default_flow_style=False, sort_keys=False, allow_unicode=True)
    os.replace(tmp, path)
    logger.info("Saved configuration to %s", path)


_SECTION_DATACLASSES: dict[str, type] = {
    "fints": FinTSConfig,
    "archive": ArchiveConfig,
    "analyzer": AnalyzerConfig,
    "logging": LoggingConfig,
    "retry": RetryConfig,
    "sync": SyncConfig,
    "notification": NotificationConfig,
}


def apply_section(cfg: AppConfig, **section: Any) -> AppConfig:
    """Return a validated copy of *cfg* with one section replaced.

    Exactly one keyword argument is expected; its name must match a field of
    :class:`AppConfig`. The new value can be either a dataclass instance of
    the correct type, or a ``dict`` of fields. ``accounts`` accepts a list of
    :class:`AccountConfig` or a list of dicts. Path-valued fields accept
    ``str`` and are coerced via :func:`_resolve_path`.

    Validation is performed by a full YAML round-trip: the candidate is
    serialized via :func:`save_config` to a temporary file and reloaded with
    :func:`load_config`. Any :class:`ValueError` raised there propagates to
    the caller — including the original messages from missing required fields.
    """
    if len(section) != 1:
        raise ValueError("apply_section expects exactly one section keyword argument.")
    name, value = next(iter(section.items()))

    if name == "accounts":
        accounts = _coerce_accounts(value)
        candidate = replace(cfg, accounts=accounts)
    elif name == "credential_file":
        candidate = replace(cfg, credential_file=_resolve_path(str(value)))
    elif name in _SECTION_DATACLASSES:
        dc_type = _SECTION_DATACLASSES[name]
        new_section = _coerce_section(dc_type, getattr(cfg, name), value)
        candidate = replace(cfg, **{name: new_section})
    else:
        raise ValueError(f"Unknown configuration section: {name!r}")

    return _validate_via_roundtrip(candidate)


def _coerce_accounts(value: Any) -> list[AccountConfig]:
    if not isinstance(value, list):
        raise ValueError("'accounts' must be a list of {iban, label} entries.")
    out: list[AccountConfig] = []
    for entry in value:
        if isinstance(entry, AccountConfig):
            out.append(entry)
            continue
        if not isinstance(entry, dict):
            raise ValueError(f"Invalid account entry: {entry!r}")
        iban = str(entry.get("iban", "")).strip()
        if not iban:
            raise ValueError("Each account entry must have a non-empty 'iban' field.")
        out.append(AccountConfig(iban=iban, label=str(entry.get("label", ""))))
    if not out:
        raise ValueError("At least one account must be configured under 'accounts'.")
    return out


def _coerce_section(dc_type: type, current: Any, value: Any) -> Any:
    """Build a section dataclass instance from a dict or a same-typed object."""
    if isinstance(value, dc_type):
        return value
    if not isinstance(value, dict):
        raise ValueError(f"Section value must be a dict or {dc_type.__name__} instance.")

    fields_by_name = {f.name: f for f in dc_type.__dataclass_fields__.values()}
    kwargs: dict[str, Any] = {}
    for key, raw in value.items():
        if key not in fields_by_name:
            raise ValueError(f"Unknown field {key!r} for section {dc_type.__name__}.")
        kwargs[key] = _coerce_field_value(fields_by_name[key], raw)

    base_kwargs = {
        f.name: getattr(current, f.name)
        for f in dc_type.__dataclass_fields__.values()
        if f.name not in kwargs
    }
    return dc_type(**base_kwargs, **kwargs)


def _coerce_field_value(field_obj: Any, raw: Any) -> Any:
    """Coerce a YAML/form-provided value to the dataclass field's declared type."""
    annotation = field_obj.type
    type_str = annotation if isinstance(annotation, str) else getattr(annotation, "__name__", str(annotation))

    if "Path" in type_str:
        if raw in (None, ""):
            raise ValueError(f"Field {field_obj.name!r} must not be empty.")
        return _resolve_path(str(raw))
    if type_str == "bool":
        if isinstance(raw, bool):
            return raw
        if isinstance(raw, str):
            return raw.strip().lower() in {"1", "true", "yes", "on"}
        return bool(raw)
    if type_str == "int":
        return int(raw)
    if type_str == "float":
        return float(raw)
    if type_str.startswith("list"):
        if isinstance(raw, list):
            return [str(x).strip() for x in raw if str(x).strip()]
        if isinstance(raw, str):
            parts = [p.strip() for chunk in raw.splitlines() for p in chunk.split(",")]
            return [p for p in parts if p]
        raise ValueError(f"Field {field_obj.name!r} must be a list.")
    return str(raw)


_VALID_LOG_LEVELS = frozenset({"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"})


def _post_validate(cfg: AppConfig) -> None:
    """Range / enum checks that are not covered by the YAML round-trip."""
    if not 1 <= cfg.analyzer.port <= 65535:
        raise ValueError(
            f"analyzer.port must be between 1 and 65535 (got {cfg.analyzer.port})."
        )
    if not 1 <= cfg.notification.smtp_port <= 65535:
        raise ValueError(
            f"notification.smtp_port must be between 1 and 65535 (got {cfg.notification.smtp_port})."
        )
    if cfg.sync.interval_minutes < 1:
        raise ValueError(
            f"sync.interval_minutes must be >= 1 (got {cfg.sync.interval_minutes})."
        )
    if cfg.sync.jitter_seconds < 0:
        raise ValueError(
            f"sync.jitter_seconds must be >= 0 (got {cfg.sync.jitter_seconds})."
        )
    if cfg.retry.max_attempts < 1:
        raise ValueError(
            f"retry.max_attempts must be >= 1 (got {cfg.retry.max_attempts})."
        )
    if cfg.retry.delay_minutes < 0:
        raise ValueError(
            f"retry.delay_minutes must be >= 0 (got {cfg.retry.delay_minutes})."
        )
    if cfg.logging.level.upper() not in _VALID_LOG_LEVELS:
        raise ValueError(
            f"logging.level must be one of {sorted(_VALID_LOG_LEVELS)} "
            f"(got {cfg.logging.level!r})."
        )
    if cfg.logging.max_bytes < 1:
        raise ValueError(
            f"logging.max_bytes must be >= 1 (got {cfg.logging.max_bytes})."
        )
    if cfg.logging.backup_count < 0:
        raise ValueError(
            f"logging.backup_count must be >= 0 (got {cfg.logging.backup_count})."
        )


def _validate_via_roundtrip(candidate: AppConfig) -> AppConfig:
    """Serialize *candidate* and reload it via :func:`load_config`."""
    tmp_dir = Path(tempfile.mkdtemp(prefix="fints_ledger_cfg_"))
    tmp_path = tmp_dir / "candidate.yaml"
    try:
        save_config(candidate, tmp_path)
        reloaded = load_config(tmp_path)
    finally:
        try:
            tmp_path.unlink(missing_ok=True)
            tmp_dir.rmdir()
        except OSError:
            pass
    _post_validate(reloaded)
    return reloaded
