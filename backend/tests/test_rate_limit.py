from app.rate_limit import InMemoryRateLimiter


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



def test_render_client_ip_uses_cloudflare_validated_header_not_forwarded_for():
    from app.rate_limit import resolve_client_ip

    assert resolve_client_ip(
        "10.0.0.4", "203.0.113.25", "8f3a2c1d9e7b6a50-SJC"
    ) == "203.0.113.25"


def test_client_supplied_forwarded_ip_is_ignored_without_cloudflare_marker():
    from app.rate_limit import resolve_client_ip

    # X-Forwarded-For is deliberately not an input to this resolver.
    assert resolve_client_ip("10.0.0.4", "198.51.100.99", None) == "10.0.0.4"


def test_invalid_cloudflare_ip_falls_back_to_socket_peer():
    from app.rate_limit import resolve_client_ip

    assert resolve_client_ip("10.0.0.4", "not-an-ip", "cloudflare-ray") == "10.0.0.4"


def test_login_email_key_is_case_and_whitespace_insensitive():
    from app.rate_limit import login_email_rate_limit_key

    assert login_email_rate_limit_key("  User@Example.com ") == "login:email:user@example.com"


def test_login_endpoint_enforces_per_email_limit_before_database_lookup(monkeypatch):
    from fastapi import HTTPException
    from app.api.routers import auth as auth_router
    from app.schemas import LoginRequest

    calls = []
    monkeypatch.setattr(auth_router.rate_limiter, "check", lambda key, limit, window: calls.append((key, limit, window)) or 42)

    class DatabaseMustNotBeQueried:
        def scalar(self, statement):
            raise AssertionError("Email rate limit must run before database lookup")

    try:
        auth_router.login(LoginRequest(email="USER@example.com", password="bad-password"), DatabaseMustNotBeQueried())
    except HTTPException as error:
        assert error.status_code == 429
        assert error.headers["Retry-After"] == "42"
    else:
        raise AssertionError("Expected per-email rate limit to reject this login")

    assert calls == [("login:email:user@example.com", 5, 900)]



def test_untrusted_or_malformed_cloudflare_marker_cannot_authorize_visitor_header():
    from app.rate_limit import resolve_client_ip

    assert resolve_client_ip("10.0.0.4", "203.0.113.25", "caller-supplied") == "10.0.0.4"
