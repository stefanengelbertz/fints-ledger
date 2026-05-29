"""FinTS Ledger — all-in-one web service entry.

``python fints-ledger.py`` (or the ``fints-ledger`` console script) loads
``config.yaml``, starts the Dash UI, and runs the in-process fetch scheduler.
"""

from __future__ import annotations

import logging
import logging.handlers
import sys

from fints_ledger.config import AppConfig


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


def main() -> None:
    from fints_ledger.server import load_config_and_state, run

    cfg, state = load_config_and_state()
    setup_logging(cfg)
    logging.getLogger(__name__).info(
        "FinTS Ledger all-in-one | accounts=%d | db=%s",
        len(cfg.accounts),
        cfg.archive.database,
    )
    run(cfg, state)


if __name__ == "__main__":
    main()
