import pytest

from app.services import web_search


@pytest.mark.parametrize("url", [
    "https://example.com/article",
    "https://www.wikipedia.org/wiki/Security",
])
def test_web_source_accepts_public_https_urls(url):
    assert web_search._is_safe_source_url(url)


@pytest.mark.parametrize("url", [
    "http://example.com/article", "javascript:alert(1)", "data:text/html,hello",
    "https://user:password@example.com/", "https://127.0.0.1/admin",
    "https://192.168.1.10/private", "https://[::1]/",
    "https://example.com:invalid/", "https:///missing-host",
])
def test_web_source_rejects_unsafe_or_malformed_urls(url):
    assert not web_search._is_safe_source_url(url)


def test_canonical_url_removes_tracking_parameters_and_fragment():
    assert web_search._canonical_url(
        "https://www.example.com/story/?utm_source=newsletter&id=7#section"
    ) == "https://example.com/story?id=7"


def test_relevance_uses_token_matches_not_substrings():
    score, matched = web_search._relevance_score(
        "cat security", "Education security guide",
        "A guide to security controls and safe systems.", "https://example.com/guide",
    )
    assert matched == 1
    assert score > 0


def test_search_ranks_title_matches_above_weak_snippet_matches(monkeypatch):
    class FakeDDGS:
        def __init__(self, timeout): pass
        def __enter__(self): return self
        def __exit__(self, *args): return False
        def text(self, query, **kwargs):
            return [
                {"title": "General technology article", "href": "https://weak.example/a",
                 "body": "A broad overview that briefly mentions vector databases and related technology."},
                {"title": "Vector databases explained", "href": "https://strong.example/vector",
                 "body": "A practical guide to vector databases, indexing, and similarity search."},
                {"title": "Vector database tutorial", "href": "https://third.example/tutorial",
                 "body": "Learn how vector databases support semantic retrieval and search."},
            ]

    monkeypatch.setattr(web_search, "DDGS", FakeDDGS)
    monkeypatch.setattr(web_search, "_wikipedia_fallback", lambda *args, **kwargs: [])
    results = web_search.search_web("vector databases", limit=3)
    assert results[0]["domain"] == "strong.example"
    assert results[1]["domain"] == "third.example"


def test_search_deduplicates_tracking_variants_and_limits_domain_dominance(monkeypatch):
    class FakeDDGS:
        def __init__(self, timeout): pass
        def __enter__(self): return self
        def __exit__(self, *args): return False
        def text(self, query, **kwargs):
            return [
                {"title": "Python official guide", "href": "https://docs.python.org/3/tutorial?utm_source=x",
                 "body": "Python tutorial documentation for language features and examples."},
                {"title": "Python guide mirror", "href": "https://www.docs.python.org/3/tutorial#top",
                 "body": "Python tutorial documentation for language features and examples."},
                {"title": "Python language guide", "href": "https://docs.python.org/3/library/",
                 "body": "Python standard library documentation and language reference."},
                {"title": "Python tutorial", "href": "https://learn.example/python",
                 "body": "Python tutorial and language learning resources for developers."},
            ]

    monkeypatch.setattr(web_search, "DDGS", FakeDDGS)
    monkeypatch.setattr(web_search, "_wikipedia_fallback", lambda *args, **kwargs: [])
    results = web_search.search_web("Python tutorial", limit=4)
    urls = [web_search._canonical_url(item["url"]) for item in results]
    assert len(urls) == len(set(urls))
    assert sum(item["domain"] == "docs.python.org" for item in results) <= 2
    assert "learn.example" in [item["domain"] for item in results]


def test_wikipedia_is_only_used_when_general_search_is_sparse(monkeypatch):
    calls = []

    class FakeDDGS:
        def __init__(self, timeout): pass
        def __enter__(self): return self
        def __exit__(self, *args): return False
        def text(self, query, **kwargs):
            return [{"title": "Python tutorial", "href": "https://python.example/tutorial",
                     "body": "Python tutorial guide with examples for developers and beginners."}]

    monkeypatch.setattr(web_search, "DDGS", FakeDDGS)
    monkeypatch.setattr(web_search, "_wikipedia_fallback", lambda *args, **kwargs: (
        calls.append(True) or [{
            "title": "Python (programming language)",
            "url": "https://en.wikipedia.org/wiki/Python_(programming_language)",
            "snippet": "Python tutorial for a high-level general-purpose programming language.",
            "domain": "en.wikipedia.org",
            "published_at": None,
        }]
    ))
    results = web_search.search_web("Python tutorial", limit=4)
    assert calls
    assert len(results) == 2


def test_wikipedia_not_used_when_general_search_has_enough_results(monkeypatch):
    calls = []

    class FakeDDGS:
        def __init__(self, timeout): pass
        def __enter__(self): return self
        def __exit__(self, *args): return False
        def text(self, query, **kwargs):
            return [
                {"title": "Python tutorial", "href": "https://one.example/python",
                 "body": "Python tutorial guide with examples for developers and beginners."},
                {"title": "Python language guide", "href": "https://two.example/python",
                 "body": "Python programming language documentation and tutorial examples."},
                {"title": "Python learning", "href": "https://three.example/python",
                 "body": "Python tutorial and programming language learning guide."},
            ]

    monkeypatch.setattr(web_search, "DDGS", FakeDDGS)
    monkeypatch.setattr(web_search, "_wikipedia_fallback", lambda *args, **kwargs: calls.append(True) or [])
    results = web_search.search_web("Python tutorial", limit=3)
    assert len(results) == 3
    assert not calls


def test_explicit_freshness_window_is_passed_to_provider(monkeypatch):
    seen = {}

    class FakeDDGS:
        def __init__(self, timeout): pass
        def __enter__(self): return self
        def __exit__(self, *args): return False
        def text(self, query, **kwargs):
            seen.update(kwargs)
            return [{"title": "India technology news today", "href": "https://news.example/india",
                     "body": "Latest India technology news and updates published today."}]

    monkeypatch.setattr(web_search, "DDGS", FakeDDGS)
    monkeypatch.setattr(web_search, "_wikipedia_fallback", lambda *args, **kwargs: [])
    web_search.search_web("India technology news today", limit=3)
    assert seen["timelimit"] == "d"


def test_empty_query_or_nonpositive_limit_returns_no_results(monkeypatch):
    def fail_if_called(*args, **kwargs):
        raise AssertionError("Search provider should not be called")

    monkeypatch.setattr(web_search, "DDGS", fail_if_called)
    assert web_search.search_web(" ", limit=5) == []
    assert web_search.search_web("Python", limit=0) == []



def test_search_uses_multiple_engines_and_extracts_page_content(monkeypatch):
    seen = {}

    class FakeDDGS:
        def __init__(self, timeout): pass
        def __enter__(self): return self
        def __exit__(self, *args): return False
        def text(self, query, **kwargs):
            seen.update(kwargs)
            return [{
                "title": "FastAPI deployment guide",
                "href": "https://docs.example/fastapi-render",
                "body": "Official FastAPI deployment guide for Render web services and production hosting.",
            }]
        def extract(self, url, fmt="text_markdown"):
            return {
                "url": url,
                "content": "# FastAPI deployment\\n\\nA detailed deployment guide with configuration, start commands, health checks, and production recommendations. " * 5,
            }

    monkeypatch.setattr(web_search, "DDGS", FakeDDGS)
    monkeypatch.setattr(web_search, "_wikipedia_fallback", lambda *args, **kwargs: [])
    results = web_search.search_web("FastAPI deployment Render", limit=3)

    assert seen["backend"] == "bing,brave,google,duckduckgo,yahoo"
    assert seen["region"] == "in-en"
    assert results[0]["content"].startswith("# FastAPI deployment")


def test_page_extraction_keeps_long_pages_for_later_relevance_selection():
    page = "Opening navigation and introduction. " * 220
    class FakeDDGS:
        def extract(self, url, fmt="text_markdown"):
            return {"url": url, "content": page}
    extracted = web_search._extract_page_text(FakeDDGS(), "https://docs.example/guide")
    assert len(extracted) > 6500
    assert extracted.startswith("Opening navigation")


def test_relevant_passage_selection_finds_answer_beyond_page_intro():
    page = (
        "# Overview\n\nThis page introduces the platform and its history.\n\n"
        "# Rate limits\n\nThe API allows 60 requests per minute per user. "
        "Requests above this limit receive HTTP 429 responses.\n\n"
        "# Contact\n\nContact the support team for assistance."
    )
    selected = web_search.select_relevant_passages("What is the API rate limit?", page)
    assert "60 requests per minute" in selected
    assert "HTTP 429" in selected
    assert "introduces the platform" not in selected


def test_relevant_passage_selection_preserves_section_heading():
    page = "# Authentication\n\nUse OAuth 2.0 access tokens for API authentication.\n\n# Billing\n\nInvoices are issued monthly."
    selected = web_search.select_relevant_passages("How does API authentication work?", page)
    assert "# Authentication" in selected
    assert "OAuth 2.0" in selected


def test_extracted_page_cleanup_removes_obvious_navigation_noise():
    cleaned = web_search._clean_extracted_text(
        "Skip to content\n\n# Main article\n\nUseful factual content.\n\nAccept all cookies"
    )
    assert "Skip to content" not in cleaned
    assert "Accept all cookies" not in cleaned
    assert "Useful factual content" in cleaned
