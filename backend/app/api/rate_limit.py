"""Basic in-process rate limiting (sliding window per client address). No external service or dependency.

Limits are per process and per address. Behind a proxy or CloudFront all users can appear as one address; the trusted
forwarding header must be configured when deploying (Phase 11). Memory is bounded: idle keys are purged.
"""
import threading
import time
from collections import deque
from typing import Callable

MAX_TRACKED_KEYS = 10_000


class SlidingWindowLimiter:
    def __init__(self, max_requests: int, window_seconds: float, clock: Callable[[], float] = time.monotonic) -> None:
        if max_requests < 1 or window_seconds <= 0:
            raise ValueError("max_requests and window_seconds must be positive.")
        self.max_requests, self.window, self._clock = max_requests, window_seconds, clock
        self._hits: dict[str, deque[float]] = {}
        self._lock = threading.Lock()

    def check(self, key: str) -> tuple[bool, int]:
        """Record a request. Returns (allowed, retry_after_seconds); a rejected request is not counted."""
        now = self._clock()
        with self._lock:
            hits = self._hits.setdefault(key, deque())
            while hits and now - hits[0] >= self.window:
                hits.popleft()
            if len(hits) >= self.max_requests:
                return False, max(1, int(self.window - (now - hits[0])) + 1)
            hits.append(now)
            if len(self._hits) > MAX_TRACKED_KEYS:
                self._purge(now)
            return True, 0

    def _purge(self, now: float) -> None:
        for k in [k for k, h in self._hits.items() if not h or now - h[-1] >= self.window]:
            del self._hits[k]
        while len(self._hits) > MAX_TRACKED_KEYS:               # still too many live keys: drop the least recently seen
            oldest = min(self._hits, key=lambda k: self._hits[k][-1])
            del self._hits[oldest]
