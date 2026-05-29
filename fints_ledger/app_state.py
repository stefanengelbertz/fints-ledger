"""Process-wide application state for the all-in-one web service."""

from __future__ import annotations

import threading
from pathlib import Path
from typing import Any

from fints_ledger.config import AppConfig, load_config, save_config


class AppState:
    """Holds live configuration, master key (optional), scheduler, and fetch lock."""

    def __init__(self, config_path: Path, cfg: AppConfig) -> None:
        self._lock = threading.RLock()
        self.config_path = Path(config_path)
        self._cfg = cfg
        self._master_key: str | None = None
        self._scheduler: Any = None
        self.fetch_lock = threading.Lock()

    @property
    def cfg(self) -> AppConfig:
        with self._lock:
            return self._cfg

    def replace_cfg(self, cfg: AppConfig) -> None:
        with self._lock:
            self._cfg = cfg

    def reload_cfg_from_disk(self) -> AppConfig:
        cfg = load_config(self.config_path)
        self.replace_cfg(cfg)
        return cfg

    def save_cfg(self, cfg: AppConfig) -> None:
        save_config(cfg, self.config_path)
        self.replace_cfg(cfg)

    @property
    def master_key(self) -> str | None:
        with self._lock:
            return self._master_key

    def set_master_key(self, key: str | None) -> None:
        with self._lock:
            self._master_key = key

    def is_unlocked(self) -> bool:
        return self.master_key is not None

    @property
    def scheduler(self) -> Any:
        with self._lock:
            return self._scheduler

    def set_scheduler(self, sched: Any) -> None:
        with self._lock:
            self._scheduler = sched
