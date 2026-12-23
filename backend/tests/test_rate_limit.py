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
