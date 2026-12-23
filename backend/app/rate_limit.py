import hashlib
import ipaddress
import re
from collections import deque
from math import ceil
from threading import Lock
from time import monotonic


# Render public ingress is proxied by Cloudflare. Trust the visitor address
# header only when the Cloudflare edge marker is present and well-formed.
# Never consume X-Forwarded-For: callers can supply or prepend arbitrary values.
_CLOUDFLARE_RAY = re.compile(r"^[0-9a-fA-F]{16}-[A-Za-z0-9]+$")


def resolve_client_ip(
    peer_ip: str | None,
    cf_connecting_ip: str | None,
    cf_ray: str | None,
) -> str:
    if cf_connecting_ip and cf_ray and _CLOUDFLARE_RAY.fullmatch(cf_ray.strip()):
        try:
            return str(ipaddress.ip_address(cf_connecting_ip.strip()))
        except ValueError:
            pass
    if peer_ip:
        try:
            return str(ipaddress.ip_address(peer_ip))
        except ValueError:
            pass
    return "unknown"


def login_email_rate_limit_key(email: str) -> str:
    normalized = email.strip().casefold()
    digest = hashlib.sha256(normalized.encode("utf-8")).hexdigest()
    return f"auth:failed-email:{digest}"


class InMemoryRateLimiter:
    """Thread-safe, bounded, per-process sliding-window limiter."""

    def __init__(self, max_keys: int = 20_000):
        self._events: dict[str, deque[float]] = {}
        self._lock = Lock()
        self._max_keys = max_keys

    def _prune_locked(self, current: float) -> None:
        stale_cutoff = current - 3600
        stale = [
            name for name, values in self._events.items()
            if not values or values[-1] <= stale_cutoff
        ]
        for name in stale:
            self._events.pop(name, None)
        # Hard bound protects the process from unbounded unique-key creation.
        while len(self._events) > self._max_keys:
            oldest = min(
                self._events,
                key=lambda name: self._events[name][-1] if self._events[name] else float("-inf"),
            )
            self._events.pop(oldest, None)

    def _retry_after_locked(self, key: str, limit: int, window_seconds: int, current: float) -> int | None:
        cutoff = current - window_seconds
        events = self._events.setdefault(key, deque())
        while events and events[0] <= cutoff:
            events.popleft()
        if len(events) >= limit:
            return max(1, ceil(window_seconds - (current - events[0])))
        return None

    def clear(self, key: str) -> None:
        with self._lock:
            self._events.pop(key, None)

    def retry_after(
        self, key: str, limit: int, window_seconds: int, now: float | None = None
    ) -> int | None:
        current = monotonic() if now is None else now
        with self._lock:
            return self._retry_after_locked(key, limit, window_seconds, current)

    def check(self, key: str, limit: int, window_seconds: int, now: float | None = None) -> int | None:
        current = monotonic() if now is None else now
        with self._lock:
            retry = self._retry_after_locked(key, limit, window_seconds, current)
            if retry is not None:
                return retry
            self._events[key].append(current)
            if len(self._events) > self._max_keys or len(self._events) > 10_000:
                self._prune_locked(current)
        return None


rate_limiter = InMemoryRateLimiter()


def login_failed_ip_rate_limit_key(email: str, client_ip: str) -> str:
    """Return a privacy-preserving failed-login key scoped to email and client IP."""
    normalized_email = email.strip().casefold()
    digest = hashlib.sha256(normalized_email.encode("utf-8")).hexdigest()
    return f"auth:failed-pair:{digest}:{client_ip}"
