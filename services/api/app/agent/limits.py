"""A small cap on model calls so one session cannot run up the bill."""

from __future__ import annotations

import threading
import time


class QueryLimiter:
    def __init__(self, limit: int = 8, window_seconds: float = 60) -> None:
        self.limit = limit
        self.window_seconds = window_seconds
        self._hits: dict[str, list[float]] = {}
        self._lock = threading.Lock()

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()

    def allow(self, user_id: str) -> bool:
        now = time.monotonic()
        with self._lock:
            recent = [
                stamp
                for stamp in self._hits.get(user_id, [])
                if now - stamp < self.window_seconds
            ]
            if len(recent) >= self.limit:
                self._hits[user_id] = recent
                return False
            recent.append(now)
            self._hits[user_id] = recent
            return True


query_limiter = QueryLimiter()
