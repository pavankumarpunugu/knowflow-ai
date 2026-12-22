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
