"""
In-process sliding-window rate limiter.

Used to throttle abusive callers of write endpoints (e.g. /appointments/request).

This is intentionally simple: a single per-process dict guarded by a lock,
suitable for one uvicorn worker. For multi-worker deployments, replace
`_default` with a shared store (Redis, Firestore counter, etc.) — the public
API of `RateLimiter` is small enough to swap implementations.
"""

from __future__ import annotations

import time
from collections import defaultdict, deque
from threading import Lock


class RateLimiter:
    """Sliding-window counter keyed by an arbitrary string scope."""

    def __init__(self) -> None:
        self._events: dict[str, deque[float]] = defaultdict(deque)
        self._lock = Lock()

    def check(self, key: str, *, max_events: int, window_seconds: int) -> tuple[bool, int]:
        """Return (allowed, retry_after_seconds).

        If `allowed` is True the event is recorded against the bucket.
        If False, no event is recorded and `retry_after_seconds` indicates how
        long the caller should wait before the oldest event in the window falls off.
        """
        now = time.monotonic()
        cutoff = now - window_seconds
        with self._lock:
            q = self._events[key]
            while q and q[0] < cutoff:
                q.popleft()
            if len(q) >= max_events:
                retry_after = max(1, int(window_seconds - (now - q[0])))
                return False, retry_after
            q.append(now)
            return True, 0

    def reset(self) -> None:
        """Drop all recorded events. Intended for tests and process restarts."""
        with self._lock:
            self._events.clear()


_default = RateLimiter()


def get_rate_limiter() -> RateLimiter:
    return _default


def reset_rate_limiter() -> None:
    _default.reset()
