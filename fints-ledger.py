#!/usr/bin/env python3
"""FinTS Ledger – legacy root launcher.

Thin wrapper around :func:`fints_ledger.cli.main` so that the historic command
``python fints-ledger.py …`` keeps working alongside the installed console
script ``fints-ledger`` (see ``pyproject.toml``).

Default base directory (``data/``, ``logs/``, ``config.yaml``) is set to the
repository root where this file lives, matching the behavior of earlier
releases. Override with the ``FINTS_LEDGER_HOME`` environment variable.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

# Ensure this directory is on sys.path so ``import fints_ledger`` works even
# when the project has not been installed via ``pip install -e .``.
_BASE_DIR = Path(__file__).resolve().parent
if str(_BASE_DIR) not in sys.path:
    sys.path.insert(0, str(_BASE_DIR))

# Preserve legacy behavior: default paths (data/, logs/, config.yaml) resolve
# relative to this script, not the user's current working directory.
os.environ.setdefault("FINTS_LEDGER_HOME", str(_BASE_DIR))

from fints_ledger.cli import main  # noqa: E402

if __name__ == "__main__":
    main()
