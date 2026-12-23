from app.evaluation import (
    citation_precision, evidence_support_rate, precision_at_k,
    unsupported_rejection_rate,
)

def test_precision_at_k():
    assert precision_at_k(["a", "b", "c"], {"a", "c"}, 3) == 2 / 3

def test_citation_precision_rejects_unknown_labels():
    assert citation_precision("Claim [S1], claim [W9].", {"S1"}) == 0.5

def test_unsupported_rejection_rate():
    fallback = "This information is not available in your Knowledge Base."
    assert unsupported_rejection_rate([fallback, "I guess it is X"], fallback) == 0.5

def test_evidence_support_rate_is_annotation_based():
    assert evidence_support_rate([True, True, False]) == 2 / 3



def test_resolve_cited_sources_keeps_only_valid_references():
    from app.evaluation import resolve_cited_sources

    sources = [
        {"label": "S1", "document": "guide.pdf"},
        {"label": "S2", "document": "manual.pdf"},
    ]
    selected, invalid = resolve_cited_sources("Supported by [S2] and [S9].", sources)
    assert selected == [sources[1]]
    assert invalid == {"S9"}


def test_resolve_cited_sources_does_not_drop_evidence_when_no_citation_is_returned():
    from app.evaluation import resolve_cited_sources

    sources = [{"label": "S1", "document": "guide.pdf"}]
    selected, invalid = resolve_cited_sources("A plain answer without citations.", sources)
    assert selected == sources
    assert invalid == set()


def test_resolve_cited_sources_rejects_all_unknown_labels():
    from app.evaluation import resolve_cited_sources

    sources = [{"label": "S1", "document": "guide.pdf"}]
    selected, invalid = resolve_cited_sources("Unsupported [S8].", sources)
    assert selected == []
    assert invalid == {"S8"}
