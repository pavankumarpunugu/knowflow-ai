from collections import deque
import ipaddress
import re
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
                stale_cutoff = current - 3600
                stale = [name for name, values in self._events.items() if not values or values[-1] <= stale_cutoff]
                for name in stale:
                    self._events.pop(name, None)
        return None


rate_limiter = InMemoryRateLimiter()


def resolve_client_ip(peer_ip: str | None, cf_connecting_ip: str | None, cf_ray: str | None) -> str:
    """Resolve a public Render client's IP using Cloudflare's validated visitor header.

    Render routes public web-service traffic through Cloudflare. Cloudflare rejects
    public requests that try to supply their own CF-Connecting-IP value. Require the
    accompanying CF-Ray marker and a syntactically valid IP; never use X-Forwarded-For,
    whose leftmost entries can be supplied by the caller.
    """
    if cf_ray and re.fullmatch(r"[0-9a-fA-F]{16,32}(?:-[A-Z]{3})?", cf_ray.strip()) and cf_connecting_ip:
        try:
            return str(ipaddress.ip_address(cf_connecting_ip.strip()))
        except ValueError:
            pass
    if peer_ip:
        try:
            return str(ipaddress.ip_address(peer_ip.strip()))
        except ValueError:
            pass
    return "unknown"


def login_email_rate_limit_key(email: str) -> str:
    """Return a case-insensitive, whitespace-normalized login identifier."""
    return f"login:email:{email.strip().casefold()}"
