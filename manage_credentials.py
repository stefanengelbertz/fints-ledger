#!/usr/bin/env python3
"""FinTS Ledger – legacy root launcher for credential management.

Thin wrapper around :func:`fints_ledger.credentials_cli.main`. Prefer the
installed console script ``fints-ledger-credentials`` (see ``pyproject.toml``).
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

_BASE_DIR = Path(__file__).resolve().parent
if str(_BASE_DIR) not in sys.path:
    sys.path.insert(0, str(_BASE_DIR))

os.environ.setdefault("FINTS_LEDGER_HOME", str(_BASE_DIR))

from fints_ledger.credentials_cli import main  # noqa: E402

if __name__ == "__main__":
    main()
