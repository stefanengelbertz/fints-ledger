"""Encrypted credential storage using Fernet (AES) with PBKDF2 key derivation.

The encrypted payload is a JSON object with ``username``, ``pin``, and
``smtp_password``. The master key is resolved via :func:`resolve_master_key`
(file → environment → ``None`` for web unlock).
"""

from __future__ import annotations

import base64
import json
import os
from pathlib import Path

from cryptography.fernet import Fernet, InvalidToken
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC

ENV_VAR = "BANKING_MASTER_KEY"
_MASTER_KEY_FILE = "var/.master_key"
_KDF_ITERATIONS = 480_000
_SALT_LENGTH = 16

_REQUIRED_CREDENTIAL_KEYS = frozenset({"username", "pin", "smtp_password"})


def _base_dir_for_cred_file(path: Path) -> Path:
    """Project root for master-key file resolution."""
    override = os.environ.get("FINTS_LEDGER_HOME")
    if override:
        return Path(override).expanduser().resolve()
    p = path.resolve()
    return p.parent.parent if p.parent.name == "var" else p.parent


def _derive_key(master_password: str, salt: bytes) -> bytes:
    kdf = PBKDF2HMAC(
        algorithm=hashes.SHA256(),
        length=32,
        salt=salt,
        iterations=_KDF_ITERATIONS,
    )
    return base64.urlsafe_b64encode(kdf.derive(master_password.encode("utf-8")))


def resolve_master_key(base_dir: Path) -> str | None:
    """Return master password from file, then env, else ``None`` (web unlock).

    Order: ``<base_dir>/var/.master_key`` (trimmed) → ``BANKING_MASTER_KEY`` env.
    """
    key_file = (base_dir / _MASTER_KEY_FILE).resolve()
    if key_file.is_file():
        raw = key_file.read_text(encoding="utf-8").strip()
        if raw:
            return raw
    env = os.environ.get(ENV_VAR, "").strip()
    if env:
        return env
    return None


def _get_master_key_or_raise(master_key: str | None) -> str:
    if not master_key:
        raise OSError(
            f"No master key available. Set {ENV_VAR}, create {_MASTER_KEY_FILE}, "
            "or unlock via the web UI."
        )
    return master_key


def store_credentials(
    path: Path,
    username: str,
    pin: str,
    *,
    smtp_password: str = "",
    master_key: str | None = None,
) -> None:
    """Encrypt and persist banking + SMTP credentials to *path*."""
    master = master_key or _get_master_key_or_raise(resolve_master_key(_base_dir_for_cred_file(path)))
    salt = os.urandom(_SALT_LENGTH)
    key = _derive_key(master, salt)
    fernet = Fernet(key)

    payload = json.dumps(
        {"username": username, "pin": pin, "smtp_password": smtp_password or ""}
    ).encode("utf-8")
    token = fernet.encrypt(payload)

    blob = salt + token
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(blob)


def load_credentials(
    path: Path,
    *,
    master_key: str | None = None,
) -> dict[str, str]:
    """Return decrypted credentials; keys ``username``, ``pin``, ``smtp_password``.

    Raises ``ValueError`` if the on-disk schema is not the current format.
    """
    if not path.exists():
        raise FileNotFoundError(f"Credential file not found: {path}")

    base = _base_dir_for_cred_file(path)
    resolved = master_key or resolve_master_key(base)
    master = _get_master_key_or_raise(resolved)

    blob = path.read_bytes()
    salt = blob[:_SALT_LENGTH]
    token = blob[_SALT_LENGTH:]

    key = _derive_key(master, salt)
    fernet = Fernet(key)

    try:
        decrypted = fernet.decrypt(token)
    except InvalidToken as exc:
        raise InvalidToken("Decryption failed – wrong master key or corrupted credential file.") from exc

    data = json.loads(decrypted)
    if not isinstance(data, dict):
        raise ValueError("Invalid credentials file – expected a JSON object.")
    missing = _REQUIRED_CREDENTIAL_KEYS - data.keys()
    if missing:
        raise ValueError(
            "Outdated credentials.enc schema. Re-create the file via "
            f"Settings → Bank Connection (missing keys: {', '.join(sorted(missing))})."
        )
    for k in _REQUIRED_CREDENTIAL_KEYS:
        if k not in data or not isinstance(data[k], str):
            raise ValueError(f"Invalid credentials.enc – field {k!r} must be a string.")
    return {
        "username": data["username"],
        "pin": data["pin"],
        "smtp_password": data["smtp_password"],
    }
