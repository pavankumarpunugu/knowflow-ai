from types import SimpleNamespace

from app import retrieval


class FakeResult:
    def mappings(self):
        return self

    def all(self):
        return [{
            "id": 1,
            "content": "DNS maps domain names to IP addresses.",
            "page_number": 1,
            "document_id": 9,
            "filename": "networking.pdf",
            "semantic_score": 0.82,
            "lexical_score": 0.12,
            "hybrid_score": 0.575,
        }]


class FakeDatabase:
    def __init__(self):
        self.statements = []

    def execute(self, statement, params=None):
        self.statements.append((str(statement), params))
        return FakeResult()


def test_owner_filtered_hnsw_retrieval_uses_iterative_scan(monkeypatch):
    monkeypatch.setattr(retrieval, "embed_texts", lambda texts: [[0.0] * 384])
    db = FakeDatabase()

    rows = retrieval.retrieve(db, owner_id=77, question="What does DNS do?")

    assert len(rows) == 1
    assert "SET LOCAL hnsw.iterative_scan = strict_order" in db.statements[0][0]
    assert "SET LOCAL hnsw.ef_search = 100" in db.statements[1][0]
    sql, params = db.statements[2]
    assert "WHERE d.owner_id = :owner_id" in sql
    assert params["owner_id"] == 77
