import ipaddress
import json
import re
from ddgs import DDGS
from urllib.parse import urlencode, urlparse
from urllib.request import Request, urlopen
from ..chat_utils import normalize_web_query

def _is_safe_source_url(value: str) -> bool:
    try:
        parsed = urlparse(value)
        if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password:
            return False
        parsed.port  # Validate malformed ports before exposing the link to clients.
        try:
            address = ipaddress.ip_address(parsed.hostname)
            if not address.is_global:
                return False
        except ValueError:
            pass
        return True
    except ValueError:
        return False


def _wikipedia_fallback(query: str, limit: int = 3) -> list[dict]:
    """Retrieve relevant article history, not only introductory summaries."""
    try:
        # Conversational question words can hide the useful search concepts.
        search_terms = re.sub(
            r"\b(?:who|what|when|where|why|how|did|does|is|are|was|were|the|a|an|explain|tell|me|about|invented|inventor|of)\b",
            " ",
            query,
            flags=re.IGNORECASE,
        )
        search_terms = re.sub(r"\s+", " ", search_terms).strip()
        search_query = search_terms or query
        params = urlencode({
            "action": "query",
            "generator": "search",
            "gsrsearch": search_query,
            "gsrlimit": limit,
            "prop": "extracts|info",
            "explaintext": 1,
            "exchars": 6000,
            "inprop": "url",
            "format": "json",
            "utf8": 1,
        })
        request = Request(
            "https://en.wikipedia.org/w/api.php?" + params,
            headers={"User-Agent": "KnowFlowAI/1.0 (public knowledge fallback)"},
        )
        with urlopen(request, timeout=6) as response:
            payload = json.loads(response.read(1_500_000).decode("utf-8"))
        pages = payload.get("query", {}).get("pages", {})
        results = []
        for item in sorted(pages.values(), key=lambda page: page.get("index", 999)):
            title = (item.get("title") or "").strip()
            extract = re.sub(r"\s+", " ", (item.get("extract") or "")).strip()
            url = (item.get("fullurl") or "").strip()
            if title and extract and _is_safe_source_url(url):
                results.append({
                    "title": title,
                    "url": url,
                    "snippet": extract[:6000],
                    "domain": "en.wikipedia.org",
                })
        return results
    except Exception:
        return []


def search_web(query: str, limit: int = 6) -> list[dict]:
    """Combine general web results with concise encyclopedia extracts."""
    normalized_query = normalize_web_query(query)
    results, seen = [], set()
    stop_words = {"the", "and", "for", "with", "from", "what", "who", "when", "where", "why", "how", "does", "did", "is", "are", "was", "were", "about", "into", "in", "on", "of", "a", "an", "to", "please", "search", "web", "internet"}
    query_terms = {term for term in re.findall(r"[a-z0-9]+", normalized_query.lower()) if len(term) > 2 and term not in stop_words}
    minimum_matches = min(2, len(query_terms))
    web_limit = max(1, limit - min(3, limit - 1))
    try:
        with DDGS(timeout=6) as ddgs:
            rows = ddgs.text(normalized_query, max_results=web_limit)
        for row in rows or []:
            url = (row.get("href") or row.get("url") or "").strip()
            title = (row.get("title") or "Web result").strip()
            body = (row.get("body") or row.get("snippet") or "").strip()
            if not _is_safe_source_url(url) or url in seen or len(body) < 45:
                continue
            # Reject generic search-engine landing pages and results that do not match the topic.
            searchable_text = f"{title} {body} {url}".lower()
            if minimum_matches and sum(term in searchable_text for term in query_terms) < minimum_matches:
                continue
            from urllib.parse import urlparse
            domain = (urlparse(url).hostname or "").lower().removeprefix("www.")
            if not domain or sum(
                1 for item in results
                if (urlparse(item["url"]).hostname or "").lower().removeprefix("www.") == domain
            ) >= 2:
                continue
            seen.add(url)
            results.append({
                "title": title[:300],
                "url": url,
                "snippet": body[:1600],
                "domain": domain,
            })
            if len(results) >= web_limit:
                break
    except Exception:
        pass

    # Search snippets often omit the exact fact a simple question needs.
    # Add short article extracts as supplementary evidence, without duplicating URLs.
    wiki_results = _wikipedia_fallback(normalized_query, limit=min(3, limit))
    for item in wiki_results:
        if item["url"] not in seen:
            results.append(item)
            seen.add(item["url"])
        if len(results) >= limit:
            break
    return results
