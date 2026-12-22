from io import BytesIO
from zipfile import ZipFile
import pytest
from app.ingestion import chunk_pages, extract_text, validate_upload

def test_chunk_pages_creates_overlapping_chunks():
    chunks = chunk_pages([(1, "knowledge " * 160)], size=120, overlap=20)
    assert len(chunks) > 1
    assert all(page == 1 and content for page, content in chunks)

def test_txt_extraction():
    assert extract_text("notes.txt", b"hello knowflow") == [(1, "hello knowflow")]

def test_reject_unsupported_file():
    with pytest.raises(ValueError, match="Unsupported"):
        extract_text("archive.zip", b"not supported")

def test_reject_fake_pdf():
    with pytest.raises(ValueError, match="signature"):
        validate_upload("fake.pdf", b"not really a pdf")

def test_reject_invalid_docx_archive():
    with pytest.raises(ValueError, match="valid Office"):
        validate_upload("fake.docx", b"not a zip archive")

def test_accept_minimal_docx_container():
    stream = BytesIO()
    with ZipFile(stream, "w") as archive:
        archive.writestr("word/document.xml", "<w:document/>")
    validate_upload("sample.docx", stream.getvalue())
