"""Background job: every N seconds, draft due follow-ups and (if switched on) automatic replies. Never sends anything."""
import logging
import threading
from typing import Callable, Optional

log = logging.getLogger("scheduler")


class Scheduler:
    def __init__(self, job: Callable[[], None], interval_seconds: int):
        self.job, self.interval = job, interval_seconds
        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None

    def start(self) -> None:
        if self.interval <= 0 or self._thread:
            return
        self._thread = threading.Thread(target=self._loop, name="email-assistant-scheduler", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=5)
            self._thread = None

    def _loop(self) -> None:
        while not self._stop.wait(self.interval):
            try:
                self.job()
            except Exception:  # a failing round must never kill the loop
                log.exception("Scheduled job failed")
