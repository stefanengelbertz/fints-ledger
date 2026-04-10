"""Encrypted credential storage using Fernet (AES) with PBKDF2 key derivation.

Credentials are stored in an encrypted file. The encryption key is derived
from a master password supplied via the BANKING_MASTER_KEY environment
variable using PBKDF2-HMAC-SHA256 with a random salt persisted alongside
the ciphertext.
"""

from __future__ import annotations

import base64
import json
import os
from pathlib import Path

from cryptography.fernet import Fernet, InvalidToken
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
from cryptography.hazmat.primitives import hashes

ENV_VAR = "BANKING_MASTER_KEY"
_KDF_ITERATIONS = 480_000
_SALT_LENGTH = 16


def _derive_key(master_password: str, salt: bytes) -> bytes:
    kdf = PBKDF2HMAC(
        algorithm=hashes.SHA256(),
        length=32,
        salt=salt,
        iterations=_KDF_ITERATIONS,
    )
    return base64.urlsafe_b64encode(kdf.derive(master_password.encode("utf-8")))


def _get_master_key() -> str:
    key = os.environ.get(ENV_VAR)
    if not key:
        raise EnvironmentError(
            f"Environment variable {ENV_VAR} is not set. "
            "It must contain the master password used to encrypt/decrypt credentials."
        )
    return key


def store_credentials(
    path: Path,
    username: str,
    pin: str,
    *,
    master_key: str | None = None,
) -> None:
    """Encrypt and persist *username* and *pin* to *path*."""
    master = master_key or _get_master_key()
    salt = os.urandom(_SALT_LENGTH)
    key = _derive_key(master, salt)
    fernet = Fernet(key)

    payload = json.dumps({"username": username, "pin": pin}).encode("utf-8")
    token = fernet.encrypt(payload)

    blob = salt + token
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(blob)


def load_credentials(
    path: Path,
    *,
    master_key: str | None = None,
) -> dict[str, str]:
    """Return ``{"username": ..., "pin": ...}`` decrypted from *path*.

    Raises ``FileNotFoundError`` if the credential file does not exist and
    ``cryptography.fernet.InvalidToken`` if the master key is wrong.
    """
    if not path.exists():
        raise FileNotFoundError(f"Credential file not found: {path}")

    master = master_key or _get_master_key()
    blob = path.read_bytes()
    salt = blob[:_SALT_LENGTH]
    token = blob[_SALT_LENGTH:]

    key = _derive_key(master, salt)
    fernet = Fernet(key)

    try:
        decrypted = fernet.decrypt(token)
    except InvalidToken:
        raise InvalidToken(
            "Decryption failed – wrong master key or corrupted credential file."
        )
    return json.loads(decrypted)
