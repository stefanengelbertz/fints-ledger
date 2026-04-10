"""SMTP email notification for FinTS Ledger.

Sends a failure report when all retry attempts have been exhausted,
or a test message to verify the SMTP configuration.
Uses only the Python standard library (``smtplib`` / ``email``).
"""

from __future__ import annotations

import logging
import os
import smtplib
import traceback
from datetime import datetime
from email.message import EmailMessage
from typing import Sequence

from .config import NotificationConfig

logger = logging.getLogger(__name__)


def _resolve_smtp_password(cfg: NotificationConfig) -> str | None:
    """Read the SMTP password from the configured environment variable.

    Returns ``None`` (and logs a warning) when the variable is unset.
    """
    password = os.environ.get(cfg.smtp_password_env, "")
    if not password:
        logger.warning(
            "SMTP password env var '%s' is not set – cannot send email.",
            cfg.smtp_password_env,
        )
        return None
    return password


def _send_email(cfg: NotificationConfig, subject: str, body: str) -> None:
    """Low-level helper: build an ``EmailMessage`` and send it via SMTP."""
    if not cfg.to_addresses:
        logger.warning("No recipients configured – skipping email.")
        return

    smtp_password = _resolve_smtp_password(cfg)
    if smtp_password is None:
        return

    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = cfg.from_address
    msg["To"] = ", ".join(cfg.to_addresses)
    msg.set_content(body)

    if cfg.smtp_use_tls:
        server = smtplib.SMTP(cfg.smtp_host, cfg.smtp_port, timeout=30)
        server.ehlo()
        server.starttls()
        server.ehlo()
    else:
        server = smtplib.SMTP(cfg.smtp_host, cfg.smtp_port, timeout=30)

    if cfg.smtp_username:
        server.login(cfg.smtp_username, smtp_password)

    server.send_message(msg)
    server.quit()
    logger.info("Email sent to %s.", ", ".join(cfg.to_addresses))


def send_failure_notification(
    cfg: NotificationConfig,
    attempts: Sequence[dict],
    final_error: Exception,
) -> None:
    """Send a failure report email.

    Parameters
    ----------
    cfg:
        Notification configuration from ``config.yaml``.
    attempts:
        List of dicts ``{"attempt": int, "timestamp": str, "error": str}``
        describing each failed attempt.
    final_error:
        The last exception that caused the final failure.
    """
    if not cfg.enabled:
        return

    subject = f"{cfg.subject_prefix} Transaction fetch FAILED after {len(attempts)} attempt(s)"

    body_lines = [
        "FinTS Ledger – Failure Report",
        "=" * 50,
        "",
        f"All {len(attempts)} attempt(s) to fetch transactions have failed.",
        "",
        "Attempt details:",
        "-" * 40,
    ]
    for entry in attempts:
        body_lines.append(
            f"  Attempt {entry['attempt']}  |  {entry['timestamp']}  |  {entry['error']}"
        )

    body_lines += [
        "",
        "Final traceback:",
        "-" * 40,
        traceback.format_exception(type(final_error), final_error, final_error.__traceback__)[-1].strip()
        if final_error.__traceback__
        else str(final_error),
        "",
        f"Report generated at {datetime.now().isoformat(timespec='seconds')}",
    ]

    try:
        _send_email(cfg, subject, "\n".join(body_lines))
    except Exception:
        logger.exception("Failed to send notification email.")


def send_test_notification(cfg: NotificationConfig) -> bool:
    """Send a test email to verify the SMTP configuration.

    Returns ``True`` on success, ``False`` on failure.
    Ignores ``cfg.enabled`` – the whole point is to test the setup.
    """
    subject = f"{cfg.subject_prefix} Test notification"
    body = (
        "FinTS Ledger – Test Notification\n"
        "=" * 50 + "\n"
        "\n"
        "This is a test message to verify that email notifications\n"
        "are configured correctly.\n"
        "\n"
        "If you received this email, the SMTP setup is working.\n"
        "\n"
        f"Sent at {datetime.now().isoformat(timespec='seconds')}\n"
    )

    try:
        _send_email(cfg, subject, body)
        return True
    except Exception:
        logger.exception("Test notification failed.")
        return False
