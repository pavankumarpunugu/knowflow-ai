# KnowFlow AI — RAG evaluation

This lightweight, deterministic evaluation module runs locally in the existing backend test suite. It adds no model calls, paid services, database tables, or infrastructure.

## Metrics

- **Precision@K:** fraction of top-K retrieved passages marked relevant in a labelled test case.
- **Citation precision:** fraction of generated citation labels that refer to supplied sources.
- **Unsupported-question rejection rate:** fraction of out-of-scope test questions answered with the exact abstention response.
- **Evidence support rate:** human-annotated fraction of answer claims supported by cited passages. This is an annotation metric, not an automatic truth detector.

## Running

From the backend directory:

\`\`\`bash
pytest -q
\`\`\`

Add a small, manually reviewed evaluation set before reporting metrics in a resume or interview. Do not claim benchmark scores until the dataset has been run and reviewed. Include in-scope questions, out-of-scope questions, ambiguous questions, adversarial instructions embedded in documents, and follow-up questions. Keep private documents and credentials out of the test fixtures.
