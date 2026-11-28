"""In-process rate limiting (NF3): a sliding window per key.

One API process serves every request today, so the counters live in memory: a restart
forgets them and a second process would count on its own. Should the API ever run as several
processes, this moves to Redis (docs/02-architecture.md, ADR-9).
"""

import time
from collections import deque
from collections.abc import Callable
from threading import Lock

Clock = Callable[[], float]


class RateLimiter:
    """At most `limit` hits per `window` seconds for each key."""

    def __init__(self, clock: Clock = time.monotonic) -> None:
        self._clock = clock  # injected so tests move time instead of sleeping
        self._hits: dict[str, deque[float]] = {}
        self._lock = Lock()  # sync routes run on a thread pool

    def hit(self, key: str, limit: int, window: float) -> float:
        """Count one request for `key`. Returns 0 when it is allowed, else the seconds until
        the next one would be. A refused request is not counted, so the window keeps moving.
        `limit <= 0` switches the limit off."""
        if limit <= 0:
            return 0.0
        now = self._clock()
        with self._lock:
            self._prune(now - window)
            hits = self._hits.setdefault(key, deque())
            if len(hits) >= limit:
                return hits[0] + window - now
            hits.append(now)
            return 0.0

    def reset(self, key: str) -> None:
        with self._lock:
            self._hits.pop(key, None)

    def _prune(self, cutoff: float) -> None:
        # Every key is swept, so keys that stopped calling do not pile up in memory. All
        # callers of one limiter use the same window (auth: one setting; MCP: one minute).
        for key in list(self._hits):
            hits = self._hits[key]
            while hits and hits[0] <= cutoff:
                hits.popleft()
            if not hits:
                del self._hits[key]

    def __len__(self) -> int:
        return len(self._hits)
