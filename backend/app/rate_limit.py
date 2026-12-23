from collections import deque
from math import ceil
from threading import Lock
from time import monotonic


class InMemoryRateLimiter:
    """Thread-safe per-process sliding-window limiter for a single Render instance."""

    def __init__(self):
        self._events: dict[str, deque[float]] = {}
        self._lock = Lock()

    def check(self, key: str, limit: int, window_seconds: int, now: float | None = None) -> int | None:
        current = monotonic() if now is None else now
        cutoff = current - window_seconds
        with self._lock:
            events = self._events.setdefault(key, deque())
            while events and events[0] <= cutoff:
                events.popleft()
            if len(events) >= limit:
                return max(1, ceil(window_seconds - (current - events[0])))
            events.append(current)
            if len(self._events) > 10_000:
                stale_cutoff = current - 3600\n                stale = [name for name, values in self._events.items() if not values or values[-1] <= stale_cutoff]
                for name in stale:
                    self._events.pop(name, None)
        return None


rate_limiter = InMemoryRateLimiter()
