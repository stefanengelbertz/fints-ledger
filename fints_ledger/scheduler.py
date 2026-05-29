"""APScheduler wrapper for periodic transaction fetch."""

from __future__ import annotations

import logging
from collections.abc import Callable
from typing import TYPE_CHECKING

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.interval import IntervalTrigger

from fints_ledger.fetch_runner import run_with_retry

if TYPE_CHECKING:
    from fints_ledger.app_state import AppState

logger = logging.getLogger(__name__)


class FetchScheduler:
    """Background scheduler bound to an :class:`AppState` instance."""

    _JOB_ID = "fints_periodic_fetch"

    def __init__(self, state: AppState) -> None:
        self._state = state
        self._sched = BackgroundScheduler()

    def _run_job(self) -> None:
        if not self._state.fetch_lock.acquire(blocking=False):
            logger.warning("Scheduled fetch skipped: another fetch is already running.")
            return
        try:
            run_with_retry(self._state.cfg, master_key=self._state.master_key, exit_on_total_failure=False)
        finally:
            self._state.fetch_lock.release()

    def reschedule(self) -> None:
        """Apply current ``state.cfg.sync`` settings to the scheduler."""
        cfg = self._state.cfg
        if self._sched.get_job(self._JOB_ID):
            self._sched.remove_job(self._JOB_ID)

        if not cfg.sync.enabled:
            logger.info("Background fetch scheduler: disabled.")
            return

        minutes = max(1, int(cfg.sync.interval_minutes))
        jitter = max(0, int(cfg.sync.jitter_seconds))
        trigger = IntervalTrigger(minutes=minutes, jitter=jitter)
        self._sched.add_job(
            self._run_job,
            trigger=trigger,
            id=self._JOB_ID,
            replace_existing=True,
            max_instances=1,
            coalesce=True,
        )
        logger.info("Background fetch scheduled every %d minute(s) (jitter %ds).", minutes, jitter)

    def start(self, *, on_started: Callable[[], None] | None = None) -> None:
        """Start the scheduler daemon thread and apply ``reschedule()``."""
        if self._sched.running:
            self.reschedule()
            return
        self._sched.start()
        self.reschedule()
        if on_started is not None:
            on_started()

    def shutdown(self, *, wait: bool = False) -> None:
        if self._sched.running:
            self._sched.shutdown(wait=wait)

    def trigger_now(self) -> bool:
        """Run a fetch immediately if the fetch lock is free.

        Returns ``False`` if another fetch is already running.
        """
        if not self._state.fetch_lock.acquire(blocking=False):
            return False
        try:
            run_with_retry(
                self._state.cfg,
                master_key=self._state.master_key,
                exit_on_total_failure=False,
            )
            return True
        finally:
            self._state.fetch_lock.release()
