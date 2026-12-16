from __future__ import annotations

from datetime import datetime, timedelta, timezone
from threading import Lock


class CircuitBreaker:
    def __init__(self, *, threshold: int, open_seconds: int) -> None:
        self.threshold = max(1, threshold)
        self.open_seconds = max(1, open_seconds)
        self._failures = 0
        self._opened_until: datetime | None = None
        self._lock = Lock()

    def is_open(self) -> bool:
        now = datetime.now(timezone.utc)
        with self._lock:
            if self._opened_until is None:
                return False
            if now >= self._opened_until:
                self._opened_until = None
                self._failures = 0
                return False
            return True

    def success(self) -> None:
        with self._lock:
            self._failures = 0
            self._opened_until = None

    def failure(self) -> None:
        with self._lock:
            self._failures += 1
            if self._failures >= self.threshold:
                self._opened_until = datetime.now(timezone.utc) + timedelta(
                    seconds=self.open_seconds
                )
