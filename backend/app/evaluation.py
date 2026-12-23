import re
from collections.abc import Iterable

_CITATION = re.compile(r"\[([SW]\d+)\]")

def precision_at_k(retrieved_ids: Iterable[str], relevant_ids: set[str], k: int = 5) -> float:
    """Fraction of top-k retrieved passages that are labelled relevant."""
    if k <= 0:
        raise ValueError("k must be positive")
    ranked = list(retrieved_ids)[:k]
    if not ranked:
        return 0.0
    return sum(1 for item in ranked if item in relevant_ids) / len(ranked)

def citation_precision(answer: str, valid_labels: set[str]) -> float:
    """Fraction of cited source labels that exist in the supplied evidence."""
    citations = _CITATION.findall(answer)
    if not citations:
        return 0.0
    return sum(1 for label in citations if label in valid_labels) / len(citations)

def unsupported_rejection_rate(outputs: Iterable[str], fallback: str) -> float:
    """Fraction of unsupported test questions answered with the exact abstention."""
    items = list(outputs)
    if not items:
        return 0.0
    expected = fallback.strip().casefold()
    return sum(1 for answer in items if answer.strip().casefold() == expected) / len(items)

def evidence_support_rate(claim_labels: Iterable[bool]) -> float:
    """Human-annotated evidence support ratio; not an automatic truth detector."""
    labels = list(claim_labels)
    if not labels:
        return 0.0
    return sum(bool(value) for value in labels) / len(labels)


def resolve_cited_sources(answer: str, sources: Iterable[dict]) -> tuple[list[dict], set[str]]:
    """Return only cited known sources and identify labels the model invented."""
    available = list(sources)
    cited = set(_CITATION.findall(answer))
    valid_labels = {str(source.get("label", "")) for source in available}
    invalid = cited - valid_labels
    if not cited:
        return available, invalid
    return [source for source in available if source.get("label") in cited], invalid
