from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from app.rate_limit import (
    InMemoryRateLimiter,
    resolve_client_ip,
    login_email_rate_limit_key,
)


def test_sliding_window_allows_requests_up_to_limit_then_blocks():
    limiter = InMemoryRateLimiter()
    assert limiter.check("login:ip", 2, 60, now=100) is None
    assert limiter.check("login:ip", 2, 60, now=101) is None
    retry_after = limiter.check("login:ip", 2, 60, now=102)
    assert retry_after == 58


def test_sliding_window_expires_old_requests_and_isolates_keys():
    limiter = InMemoryRateLimiter()
    assert limiter.check("user-a", 1, 60, now=100) is None
    assert limiter.check("user-a", 1, 60, now=101) == 59
    assert limiter.check("user-b", 1, 60, now=101) is None
    assert limiter.check("user-a", 1, 60, now=160) is None


def test_retry_after_checks_without_counting_an_attempt():
    limiter = InMemoryRateLimiter()
    assert limiter.retry_after("email", 2, 60, now=100) is None
    assert limiter.check("email", 2, 60, now=100) is None
    assert limiter.check("email", 2, 60, now=101) is None
    assert limiter.retry_after("email", 2, 60, now=102) == 58


def test_resolves_cloudflare_visitor_ip_only_with_valid_ray_marker():
    assert resolve_client_ip(
        "10.0.0.2",
        "203.0.113.9",
        "0123456789abcdef-SIN",
    ) == "203.0.113.9"


@pytest.mark.parametrize(
    "visitor_ip,ray",
    [
        ("203.0.113.9", None),
        ("not-an-ip", "0123456789abcdef-SIN"),
        ("203.0.113.9", "forged"),
    ],
)
def test_untrusted_or_malformed_proxy_headers_fall_back_to_socket_peer(visitor_ip, ray):
    assert resolve_client_ip("10.0.0.2", visitor_ip, ray) == "10.0.0.2"


def test_invalid_peer_falls_back_to_unknown():
    assert resolve_client_ip("not-an-ip", None, None) == "unknown"


def test_email_rate_limit_key_normalizes_case_and_does_not_store_email():
    first = login_email_rate_limit_key(" User@Example.com ")
    second = login_email_rate_limit_key("user@example.com")
    assert first == second
    assert "user@example.com" not in first


def test_login_endpoint_limits_failed_attempts_per_email(monkeypatch):
    from app.api.routers import auth

    limiter = InMemoryRateLimiter()
    monkeypatch.setattr(auth, "rate_limiter", limiter)
    monkeypatch.setattr(auth, "verify_password", lambda password, encoded: False)

    class FakeDb:
        def scalar(self, statement):
            return SimpleNamespace(password_hash="not-used")

    payload = auth.LoginRequest(email="victim@example.com", password="wrong-password")
    request = SimpleNamespace(state=SimpleNamespace(client_ip="203.0.113.7"))
    for _ in range(5):
        with pytest.raises(HTTPException) as exc:
            auth.login(payload, request, FakeDb())
        assert exc.value.status_code == 401

    with pytest.raises(HTTPException) as exc:
        auth.login(payload, request, FakeDb())
    assert exc.value.status_code == 429
    assert int(exc.value.headers["Retry-After"]) > 0


def test_successful_login_resets_failed_email_counter(monkeypatch):
    from app.api.routers import auth

    limiter = InMemoryRateLimiter()
    monkeypatch.setattr(auth, "rate_limiter", limiter)
    monkeypatch.setattr(auth, "verify_password", lambda password, encoded: True)
    payload = auth.LoginRequest(email="person@example.com", password="correct-password")
    request = SimpleNamespace(state=SimpleNamespace(client_ip="203.0.113.8"))
    key = login_email_rate_limit_key(payload.email)
    pair_key = auth.login_failed_ip_rate_limit_key(payload.email, "203.0.113.8")
    for _ in range(49):
        limiter.check(key, 50, 900)
    for _ in range(4):
        limiter.check(pair_key, 5, 900)

    class FakeDb:
        def scalar(self, statement):
            return SimpleNamespace(id=7, email="person@example.com", password_hash="stored-hash")
        def commit(self):
            pass

    monkeypatch.setattr(auth, "password_hash_needs_upgrade", lambda value: False)
    result = auth.login(payload, request, FakeDb())
    assert result.access_token
    assert limiter.retry_after(key, 50, 900) is None
    assert limiter.retry_after(pair_key, 5, 900) is None


def test_failed_login_key_is_scoped_to_email_and_ip_and_hides_email():
    from app.rate_limit import login_failed_ip_rate_limit_key

    first = login_failed_ip_rate_limit_key("User@example.com", "203.0.113.1")
    assert first == login_failed_ip_rate_limit_key(" user@EXAMPLE.com ", "203.0.113.1")
    assert first != login_failed_ip_rate_limit_key("user@example.com", "203.0.113.2")
    assert "user@example.com" not in first


def test_login_uses_pair_limit_and_higher_email_only_backstop(monkeypatch):
    from types import SimpleNamespace
    from app.api.routers import auth
    from app.schemas import LoginRequest

    limiter = InMemoryRateLimiter()
    monkeypatch.setattr(auth, "rate_limiter", limiter)
    monkeypatch.setattr(auth, "verify_password", lambda password, encoded: False)
    request = SimpleNamespace(state=SimpleNamespace(client_ip="203.0.113.5"))

    class FakeDb:
        def scalar(self, statement):
            return SimpleNamespace(password_hash="unused")

    payload = LoginRequest(email="victim@example.com", password="wrong-password")
    for _ in range(5):
        with pytest.raises(HTTPException) as exc:
            auth.login(payload, request, FakeDb())
        assert exc.value.status_code == 401

    with pytest.raises(HTTPException) as exc:
        auth.login(payload, request, FakeDb())
    assert exc.value.status_code == 429

    other_ip = SimpleNamespace(state=SimpleNamespace(client_ip="203.0.113.6"))
    with pytest.raises(HTTPException) as exc:
        auth.login(payload, other_ip, FakeDb())
    assert exc.value.status_code == 401


def test_login_email_only_backstop_is_higher_than_single_ip_limit(monkeypatch):
    from types import SimpleNamespace
    from app.api.routers import auth
    from app.schemas import LoginRequest

    limiter = InMemoryRateLimiter()
    monkeypatch.setattr(auth, "rate_limiter", limiter)
    monkeypatch.setattr(auth, "verify_password", lambda password, encoded: False)
    payload = LoginRequest(email="victim@example.com", password="wrong-password")

    class FakeDb:
        def scalar(self, statement):
            return SimpleNamespace(password_hash="unused")

    for index in range(10):
        request = SimpleNamespace(state=SimpleNamespace(client_ip=f"203.0.113.{index + 1}"))
        with pytest.raises(HTTPException) as exc:
            auth.login(payload, request, FakeDb())
        assert exc.value.status_code == 401
