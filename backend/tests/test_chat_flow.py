from io import BytesIO
from types import SimpleNamespace
import inspect

import pytest
from fastapi import HTTPException

from app import main
from app.api.routers import chat as chat_router, documents as documents_router
from app.schemas import AskRequest


class FakeUploadDatabase:
    def __init__(self):
        self.added = []
        self.added_many = []
        self.committed = False

    def add(self, value):
        self.added.append(value)

    def flush(self):
        for value in self.added:
            if getattr(value, "id", None) is None:
                value.id = 42

    def add_all(self, values):
        self.added_many.extend(values)

    def commit(self):
        self.committed = True

    def refresh(self, value):
        return None

    def rollback(self):
        return None


class FakeChatDatabase:
    def __init__(self, conversation, previous_rows):
        self.conversation = conversation
        self.previous_rows = previous_rows
        self.scalar_calls = 0

    def scalar(self, statement):
        self.scalar_calls += 1
        return self.conversation if self.scalar_calls == 1 else None

    def scalars(self, statement):
        return SimpleNamespace(all=lambda: self.previous_rows)

    def add(self, value):
        return None

    def flush(self):
        return None

    def commit(self):
        raise AssertionError("A failed web search must not commit the offer as a searching status.")


def test_upload_document_is_sync_and_reads_underlying_upload_file(monkeypatch):
    assert not inspect.iscoroutinefunction(main.upload_document)
    monkeypatch.setattr(documents_router, "extract_text", lambda filename, data: [(1, "uploaded content")])
    monkeypatch.setattr(documents_router, "chunk_pages", lambda pages, size, overlap: [(1, "uploaded content")])
    monkeypatch.setattr(
        documents_router,
        "embed_texts",
        lambda texts: [[0.0] * documents_router.settings.embedding_dimensions for _ in texts],
    )
    upload = SimpleNamespace(
        filename="notes.txt",
        content_type="text/plain",
        file=BytesIO(b"uploaded content"),
    )
    db = FakeUploadDatabase()

    document = main.upload_document(upload, SimpleNamespace(id=7), db)

    assert document.filename == "notes.txt"
    assert document.chunk_count == 1
    assert db.committed
    assert len(db.added_many) == 1
    assert upload.file.read() == b""


def test_failed_web_search_preserves_original_permission_offer(monkeypatch):
    offer = "This information is not available in your Knowledge Base. Would you like me to search the web for an answer?"
    conversation = SimpleNamespace(id=11, title="Python decorators", updated_at=None)
    previous_rows = [
        SimpleNamespace(role="assistant", content=offer),
        SimpleNamespace(role="user", content="Explain Python decorators"),
    ]
    db = FakeChatDatabase(conversation, previous_rows)

    def fail_search(query):
        raise RuntimeError("temporary search provider failure")

    monkeypatch.setattr(chat_router, "search_web", fail_search)
    payload = AskRequest(question="Yes", conversation_id=11, web_search_consent=True)

    with pytest.raises(HTTPException) as error:
        main.chat_stream(payload, SimpleNamespace(id=7), db)

    assert error.value.status_code == 502
    assert previous_rows[0].content == offer
