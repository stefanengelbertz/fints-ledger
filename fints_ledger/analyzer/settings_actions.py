"""Pure save actions used by the Settings tab callbacks.

These helpers contain the validate-and-persist logic shared by every
"Save …" button in the Settings panel. Keeping them separated from the
Dash callback decorators makes them straightforward to unit-test.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any

from fints_ledger.app_state import AppState
from fints_ledger.config import apply_section
from fints_ledger.credential_store import load_credentials, store_credentials
from fints_ledger.notification import send_test_notification

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class SaveResult:
    ok: bool
    feedback: str
    message: str


def _ok(feedback: str, message: str | None = None) -> SaveResult:
    return SaveResult(ok=True, feedback=feedback, message=message or feedback)


def _err(feedback: str, message: str | None = None) -> SaveResult:
    return SaveResult(ok=False, feedback=feedback, message=message or feedback)


def save_fints(state: AppState, *, endpoint: str, product_id: str) -> SaveResult:
    """Persist the FinTS endpoint and product id. ``blz`` stays auto-derived."""
    try:
        new_cfg = apply_section(
            state.cfg,
            fints={"endpoint": endpoint.strip(), "product_id": product_id.strip()},
        )
    except Exception as exc:
        return _err(f"Save rejected: {exc}")
    state.save_cfg(new_cfg)
    return _ok("FinTS settings saved.")


def _load_existing_credentials(state: AppState) -> dict[str, str] | str:
    """Return the decrypted credentials or an error message string."""
    path = state.cfg.credential_file
    if not path.exists():
        return {"username": "", "pin": "", "smtp_password": ""}
    try:
        return load_credentials(path, master_key=state.master_key)
    except Exception as exc:
        logger.exception("Could not load existing credentials.")
        return f"Could not read existing credentials: {exc}"


def save_credentials(
    state: AppState,
    *,
    username: str,
    pin: str,
    replace_all: bool = False,
) -> SaveResult:
    """Update banking username + PIN in credentials.enc; preserves the SMTP password."""
    if not state.is_unlocked():
        return _err("Unlock master key first.")

    existing_or_err = _load_existing_credentials(state)
    if isinstance(existing_or_err, str):
        return _err(existing_or_err)
    existing = existing_or_err

    new_username = username.strip() if (replace_all or username) else existing["username"]
    new_pin = pin.strip() if (replace_all or pin) else existing["pin"]

    if not new_username or not new_pin:
        return _err("Banking username and PIN must not be empty.")

    try:
        store_credentials(
            state.cfg.credential_file,
            new_username,
            new_pin,
            smtp_password=existing["smtp_password"],
            master_key=state.master_key,
        )
    except Exception as exc:
        logger.exception("Failed to write credentials.enc")
        return _err(f"Save failed: {exc}")
    return _ok("Credentials saved.")


def save_smtp_password(
    state: AppState,
    *,
    smtp_password: str,
    replace: bool = False,
) -> SaveResult:
    """Update only the SMTP password in credentials.enc, preserving username + PIN."""
    if not state.is_unlocked():
        return _err("Unlock master key first.")

    existing_or_err = _load_existing_credentials(state)
    if isinstance(existing_or_err, str):
        return _err(existing_or_err)
    existing = existing_or_err

    if not existing["username"] or not existing["pin"]:
        return _err(
            "Set banking username and PIN under Bank connection before saving an SMTP password."
        )

    if smtp_password or replace:
        new_smtp = smtp_password.strip()
    else:
        return _err("Provide a new password, or tick the replace flag to clear it.")

    try:
        store_credentials(
            state.cfg.credential_file,
            existing["username"],
            existing["pin"],
            smtp_password=new_smtp,
            master_key=state.master_key,
        )
    except Exception as exc:
        logger.exception("Failed to write credentials.enc")
        return _err(f"Save failed: {exc}")
    return _ok("SMTP password saved." if new_smtp else "SMTP password cleared.")


def save_accounts(state: AppState, *, rows: list[dict[str, str]]) -> SaveResult:
    cleaned = [
        {"iban": (r.get("iban") or "").strip(), "label": (r.get("label") or "").strip()}
        for r in rows
        if (r.get("iban") or "").strip()
    ]
    if not cleaned:
        return _err("At least one account with a non-empty IBAN is required.")
    try:
        new_cfg = apply_section(state.cfg, accounts=cleaned)
    except Exception as exc:
        return _err(f"Save rejected: {exc}")
    state.save_cfg(new_cfg)
    return _ok("Accounts saved.")


def save_sync(state: AppState, *, sync: dict[str, Any]) -> SaveResult:
    try:
        new_cfg = apply_section(state.cfg, sync=sync)
    except Exception as exc:
        return _err(f"Save rejected: {exc}")
    state.save_cfg(new_cfg)
    sched = state.scheduler
    if sched is not None:
        try:
            sched.reschedule()
        except Exception:
            logger.exception("Scheduler reschedule failed after sync save.")
    return _ok("Sync settings saved.")


def save_notification(state: AppState, *, notification: dict[str, Any]) -> SaveResult:
    try:
        new_cfg = apply_section(state.cfg, notification=notification)
    except Exception as exc:
        return _err(f"Save rejected: {exc}")
    state.save_cfg(new_cfg)
    return _ok("Notification settings saved.")


def save_archive(state: AppState, *, archive: dict[str, Any]) -> SaveResult:
    try:
        new_cfg = apply_section(state.cfg, archive=archive)
    except Exception as exc:
        return _err(f"Save rejected: {exc}")
    state.save_cfg(new_cfg)
    return _ok("Archive settings saved. Restart required for database path changes.", "Archive settings saved.")


def save_analyzer(state: AppState, *, analyzer: dict[str, Any]) -> SaveResult:
    try:
        new_cfg = apply_section(state.cfg, analyzer=analyzer)
    except Exception as exc:
        return _err(f"Save rejected: {exc}")
    state.save_cfg(new_cfg)
    return _ok(
        "Analyzer settings saved. Restart required for host/port/invests-db changes.",
        "Analyzer settings saved.",
    )


def save_logging(state: AppState, *, logging_section: dict[str, Any]) -> SaveResult:
    try:
        new_cfg = apply_section(state.cfg, logging=logging_section)
    except Exception as exc:
        return _err(f"Save rejected: {exc}")
    state.save_cfg(new_cfg)
    return _ok(
        "Logging settings saved. Restart required for file/rotation changes.",
        "Logging settings saved.",
    )


def save_retry(state: AppState, *, retry: dict[str, Any]) -> SaveResult:
    try:
        new_cfg = apply_section(state.cfg, retry=retry)
    except Exception as exc:
        return _err(f"Save rejected: {exc}")
    state.save_cfg(new_cfg)
    return _ok("Retry settings saved.")


def save_credential_file(state: AppState, *, path: str) -> SaveResult:
    try:
        new_cfg = apply_section(state.cfg, credential_file=path.strip())
    except Exception as exc:
        return _err(f"Save rejected: {exc}")
    state.save_cfg(new_cfg)
    return _ok(
        "Credential file path saved. Restart the app for it to take effect.",
        "Credential file path saved.",
    )


def send_test_email(state: AppState) -> str:
    if not state.is_unlocked():
        return "Unlock the master key first."
    try:
        creds = load_credentials(state.cfg.credential_file, master_key=state.master_key)
    except Exception as exc:
        return f"Could not read credentials: {exc}"
    ok = send_test_notification(state.cfg.notification, smtp_password=creds.get("smtp_password"))
    return "Test email sent." if ok else "Test email failed — see server log for details."
