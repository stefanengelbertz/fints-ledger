#!/usr/bin/env python3
"""FinTS Ledger: interactive helper to create, update, or verify encrypted banking credentials.

Usage:
    BANKING_MASTER_KEY="secret" python manage_credentials.py store
    BANKING_MASTER_KEY="secret" python manage_credentials.py verify
"""

from __future__ import annotations

import argparse
import getpass
import sys
from pathlib import Path

from modules.credential_store import load_credentials, store_credentials

DEFAULT_CREDENTIAL_FILE = Path(__file__).resolve().parent / "credentials.enc"


def cmd_store(args: argparse.Namespace) -> None:
    path = Path(args.file)
    print(f"Storing encrypted credentials to {path}")
    username = input("Banking user ID (login as required by your bank): ").strip()
    if not username:
        print("Error: username must not be empty.", file=sys.stderr)
        sys.exit(1)

    pin = getpass.getpass("Banking PIN: ")
    pin_confirm = getpass.getpass("Confirm PIN: ")
    if pin != pin_confirm:
        print("Error: PINs do not match.", file=sys.stderr)
        sys.exit(1)

    store_credentials(path, username, pin)
    print("Credentials stored successfully.")


def cmd_verify(args: argparse.Namespace) -> None:
    path = Path(args.file)
    print(f"Verifying credentials from {path} ...")
    try:
        creds = load_credentials(path)
    except FileNotFoundError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        sys.exit(1)
    except Exception as exc:
        print(f"Decryption failed: {exc}", file=sys.stderr)
        sys.exit(1)

    masked_pin = creds["pin"][0] + "*" * (len(creds["pin"]) - 1) if creds["pin"] else ""
    print(f"  Username : {creds['username']}")
    print(f"  PIN      : {masked_pin}")
    print("Verification successful.")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Manage encrypted banking credentials."
    )
    parser.add_argument(
        "-f",
        "--file",
        default=str(DEFAULT_CREDENTIAL_FILE),
        help="Path to the encrypted credential file (default: %(default)s)",
    )
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("store", help="Store new credentials (interactive)")
    sub.add_parser("verify", help="Verify that stored credentials can be decrypted")
    args = parser.parse_args()

    if args.command == "store":
        cmd_store(args)
    elif args.command == "verify":
        cmd_verify(args)


if __name__ == "__main__":
    main()
