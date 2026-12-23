import pytest

from app.services.web_search import _is_safe_source_url


@pytest.mark.parametrize(
    "url",
    [
        "https://example.com/article",
        "https://www.wikipedia.org/wiki/Security",
    ],
)
def test_web_source_accepts_public_https_urls(url):
    assert _is_safe_source_url(url)


@pytest.mark.parametrize(
    "url",
    [
        "http://example.com/article",
        "javascript:alert(1)",
        "data:text/html,hello",
        "https://user:password@example.com/",
        "https://127.0.0.1/admin",
        "https://192.168.1.10/private",
        "https://[::1]/",
        "https://example.com:invalid/",
        "https:///missing-host",
    ],
)
def test_web_source_rejects_unsafe_or_malformed_urls(url):
    assert not _is_safe_source_url(url)
