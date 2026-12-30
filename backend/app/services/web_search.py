import ipaddress
import json
import logging
import math
import re
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse
from urllib.request import Request, urlopen

from ddgs import DDGS

from ..chat_utils import normalize_web_query

logger = logging.getLogger(__name__)

_STOP_WORDS = {
    "a", "an", "and", "are", "as", "at", "about", "be", "been", "being",
    "by", "can", "could", "did", "do", "does", "for", "from", "had", "has",
    "have", "how", "i", "in", "into", "is", "it", "its", "me", "of", "on",
    "or", "our", "please", "should", "that", "the", "their", "them", "there",
    "these", "this", "those", "to", "was", "we", "were", "what", "when",
    "where", "which", "who", "why", "will", "with", "would", "you", "your",
    "search", "web", "internet", "latest", "recent", "current", "today",
}
_TRACKING_PARAMS = {"fbclid", "gclid", "mc_cid", "mc_eid", "ref", "source"}


def _is_safe_source_url(value: str) -> bool:
    try:
        parsed = urlparse(value)
        if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password:
            return False
        parsed.port
        try:
            address = ipaddress.ip_address(parsed.hostname)
            if not address.is_global:
                return False
        except ValueError:
            pass
        return True
    except ValueError:
        return False


def _canonical_url(value: str) -> str:
    """Remove fragments and common tracking parameters for stable deduplication."""
    parsed = urlparse(value)
    query = [
        (key, val) for key, val in parse_qsl(parsed.query, keep_blank_values=True)
        if not key.lower().startswith("utm_") and key.lower() not in _TRACKING_PARAMS
    ]
    return urlunparse((
        parsed.scheme.lower(),
        (parsed.hostname or "").lower().removeprefix("www.") + (f":{parsed.port}" if parsed.port else ""),
        parsed.path.rstrip("/") or "/",
        "",
        urlencode(query, doseq=True),
        "",
    ))


def _query_terms(query: str) -> set[str]:
    return {
        token for token in re.findall(r"[a-z0-9]+", query.lower())
        if len(token) > 1 and token not in _STOP_WORDS
    }


def _relevance_score(query: str, title: str, snippet: str, url: str) -> tuple[float, int]:
    """Score actual token overlap, weighting title matches above snippet matches."""
    terms = _query_terms(query)
    if not terms:
        return 0.0, 0
    title_tokens = set(re.findall(r"[a-z0-9]+", title.lower()))
    snippet_tokens = set(re.findall(r"[a-z0-9]+", snippet.lower()))
    path_tokens = set(re.findall(r"[a-z0-9]+", url.lower()))
    title_hits = len(terms & title_tokens)
    snippet_hits = len(terms & snippet_tokens)
    path_hits = len(terms & path_tokens)
    matched = len((terms & title_tokens) | (terms & snippet_tokens) | (terms & path_tokens))
    normalized_query = " ".join(re.findall(r"[a-z0-9]+", query.lower()))
    normalized_text = " ".join(re.findall(r"[a-z0-9]+", f"{title} {snippet}".lower()))
    phrase_bonus = 3.0 if normalized_query and normalized_query in normalized_text else 0.0
    coverage = matched / len(terms)
    score = (title_hits * 4.0) + (snippet_hits * 1.5) + (path_hits * 0.5) + phrase_bonus + coverage
    hostname = (urlparse(url).hostname or "").lower()
    if hostname.endswith((".gov", ".gov.in", ".edu", ".edu.in", ".int")):
        score += 2.0
    return score, matched


def _freshness_window(query: str) -> str | None:
    """Apply a time filter only when the question explicitly requests a bounded period."""
    text = query.lower()
    if re.search(r"\b(today|past 24 hours|last 24 hours)\b", text):
        return "d"
    if re.search(r"\b(this week|past week|last week|weekly)\b", text):
        return "w"
    if re.search(r"\b(this month|past month|last month|monthly)\b", text):
        return "m"
    return None


def _wikipedia_fallback(query: str, limit: int = 3) -> list[dict]:
    """Use Wikipedia only as a supplementary source when general search is sparse."""
    try:
        search_terms = re.sub(
            r"\b(?:who|what|when|where|why|how|did|does|is|are|was|were|the|a|an|explain|tell|me|about|invented|inventor|of)\b",
            " ",
            query,
            flags=re.IGNORECASE,
        )
        search_terms = re.sub(r"\s+", " ", search_terms).strip()
        params = urlencode({
            "action": "query",
            "generator": "search",
            "gsrsearch": search_terms or query,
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
                    "published_at": None,
                })
        return results
    except Exception as exc:
        logger.debug("Wikipedia fallback unavailable: %s", exc)
        return []


def _select_diverse_results(candidates: list[tuple[float, int, dict]], limit: int) -> list[dict]:
    """Keep relevance order while avoiding a result list dominated by one host."""
    selected, deferred, domain_counts = [], [], {}
    for candidate in sorted(candidates, key=lambda item: (-item[0], item[1])):
        result = candidate[2]
        domain = result["domain"]
        if domain_counts.get(domain, 0) == 0:
            selected.append(result)
            domain_counts[domain] = 1
        elif domain_counts[domain] < 2:
            deferred.append(candidate)
            domain_counts[domain] = domain_counts.get(domain, 0) + 1
        if len(selected) >= limit:
            break
    if len(selected) < limit:
        for _, _, result in deferred:
            if result not in selected:
                selected.append(result)
                if len(selected) >= limit:
                    break
    return selected[:limit]


def _clean_extracted_text(content: str) -> str:
    """Remove obvious page chrome while preserving headings, lists, and source wording."""
    content = content.replace("\r\n", "\n").replace("\r", "\n")
    content = re.sub(r"(?m)^\s*(?:skip to (?:main )?content|open menu|close menu|table of contents|cookie preferences|accept all cookies|privacy preferences)\s*$", "", content, flags=re.IGNORECASE)
    content = re.sub(r"(?m)^\s*(?:share this (?:page|article)|follow us|related articles|you may also like)\s*$", "", content, flags=re.IGNORECASE)
    content = re.sub(r"\n{3,}", "\n\n", content)
    return content.strip()


def _extract_page_text(ddgs, url: str) -> str:
    """Extract readable page text through DDGS; keep snippets when extraction is unavailable."""
    if not _is_safe_source_url(url):
        return ""
    try:
        payload = ddgs.extract(url, fmt="text_markdown")
        if isinstance(payload, dict):
            final_url = str(payload.get("url") or url).strip()
            content = str(payload.get("content") or payload.get("text") or "")
        elif isinstance(payload, str):
            final_url, content = url, payload
        else:
            return ""
        # Do not accept cross-host redirects or non-public destinations as evidence.
        if not _is_safe_source_url(final_url):
            return ""
        if (urlparse(final_url).hostname or "").lower() != (urlparse(url).hostname or "").lower():
            return ""
        content = _clean_extracted_text(content)
        # Retain enough of long pages for question-aware passage selection.
        return content[:24000] if len(content) >= 240 else ""
    except Exception as exc:
        logger.debug("Could not extract web page %s: %s", url, exc)
        return ""


def select_relevant_passages(query: str, content: str, max_chars: int = 6000) -> str:
    """Select query-relevant passages from the whole extracted page, not just its opening."""
    cleaned = _clean_extracted_text(content or "")
    if not cleaned or max_chars <= 0:
        return ""
    terms = _query_terms(normalize_web_query(query))
    blocks = [block.strip() for block in re.split(r"\n\s*\n", cleaned) if block.strip()]
    grouped = []
    pending_heading = ""
    for block in blocks:
        if re.match(r"^#{1,6}\s+", block):
            pending_heading = block
            continue
        grouped.append((pending_heading + "\n" if pending_heading else "") + block)
        pending_heading = ""
    if pending_heading:
        grouped.append(pending_heading)
    if not grouped:
        return cleaned[:max_chars]
    passages = []
    for index, block in enumerate(grouped):
        if len(block) <= 1500:
            passages.append((index, block))
            continue
        sentences = re.split(r"(?<=[.!?])\s+(?=[A-Z0-9#])", block)
        current = ""
        for sentence in sentences:
            candidate = (current + " " + sentence).strip()
            if current and len(candidate) > 1300:
                passages.append((index, current))
                current = sentence
            else:
                current = candidate
        if current:
            passages.append((index, current))
    if not terms:
        return "\n\n".join(text for _, text in passages)[:max_chars]
    ranked = []
    for order, passage in passages:
        tokens = set(re.findall(r"[a-z0-9]+", passage.lower()))
        hits = len(terms & tokens)
        if hits:
            ranked.append((hits * 2.0 + hits / len(terms), order, passage))
    if not ranked:
        return cleaned[:max_chars]
    chosen = []
    used = 0
    for _, order, passage in sorted(ranked, key=lambda item: (-item[0], item[1])):
        addition = len(passage) + (2 if chosen else 0)
        if used + addition > max_chars:
            continue
        chosen.append((order, passage))
        used += addition
        if used >= max_chars * 0.85:
            break
    if not chosen:
        return cleaned[:max_chars]
    return "\n\n".join(passage for _, passage in sorted(chosen, key=lambda item: item[0]))


def search_web(query: str, limit: int = 6) -> list[dict]:
    """Search several independent engines, rank evidence, then extract the best pages."""
    if limit <= 0 or not query.strip():
        return []
    normalized_query = normalize_web_query(query)
    terms = _query_terms(normalized_query)
    minimum_matches = 1 if len(terms) <= 2 else max(2, math.ceil(len(terms) * 0.25))
    candidates: list[tuple[float, int, dict]] = []
    seen: set[str] = set()
    freshness = _freshness_window(query)
    search_args = {"max_results": min(max(limit * 3, 10), 30), "region": "in-en"}
    if freshness:
        search_args["timelimit"] = freshness

    rows = []
    try:
        with DDGS(timeout=10) as ddgs:
            try:
                rows = ddgs.text(
                    normalized_query,
                    backend="bing,brave,google,duckduckgo,yahoo",
                    **search_args,
                )
            except Exception as exc:
                logger.warning("Multi-engine web search failed; retrying automatic backend: %s", exc)
                rows = ddgs.text(normalized_query, backend="auto", **search_args)
            if not rows:
                rows = ddgs.text(normalized_query, backend="auto", **search_args)
    except Exception as exc:
        logger.warning("Public web search providers unavailable: %s", exc)

    for index, row in enumerate(rows or []):
        url = str(row.get("href") or row.get("url") or "").strip()
        title = str(row.get("title") or "Web result").strip()
        snippet = str(row.get("body") or row.get("snippet") or "").strip()
        if not _is_safe_source_url(url) or len(snippet) < 25:
            continue
        canonical = _canonical_url(url)
        if canonical in seen:
            continue
        score, matched = _relevance_score(normalized_query, title, snippet, url)
        if matched < minimum_matches:
            continue
        domain = (urlparse(url).hostname or "").lower().removeprefix("www.")
        if not domain:
            continue
        seen.add(canonical)
        candidates.append((score, index, {
            "title": title[:300],
            "url": url,
            "snippet": snippet[:1800],
            "domain": domain,
            "published_at": str(row.get("date") or row.get("published") or "").strip() or None,
        }))

    results = _select_diverse_results(candidates, limit)
    fallback_target = min(3, limit)
    if len(results) < fallback_target:
        wiki_candidates = []
        for index, item in enumerate(_wikipedia_fallback(normalized_query, limit=min(6, limit * 2))):
            canonical = _canonical_url(item["url"])
            if canonical in seen:
                continue
            score, matched = _relevance_score(normalized_query, item["title"], item["snippet"], item["url"])
            if matched < minimum_matches:
                continue
            seen.add(canonical)
            wiki_candidates.append((score, index, item))
        results.extend(_select_diverse_results(wiki_candidates, limit - len(results)))

    # Extract a small number of the highest-ranked pages for substantive grounding.
    # Search snippets remain available whenever a publisher blocks extraction.
    if results:
        try:
            with DDGS(timeout=8) as extractor:
                for result in results[:min(5, len(results))]:
                    page_text = _extract_page_text(extractor, result["url"])
                    if page_text:
                        result["content"] = page_text
        except Exception as exc:
            logger.info("Web page extraction unavailable; retaining search snippets: %s", exc)
    return results[:limit]
