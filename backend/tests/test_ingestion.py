from app.ingestion import chunk_pages, extract_text

def test_chunk_pages_creates_overlapping_chunks():
    chunks = chunk_pages([(1, "knowledge " * 160)], size=120, overlap=20)
    assert len(chunks) > 1
    assert all(page == 1 and content for page, content in chunks)

def test_txt_extraction():
    assert extract_text("notes.txt", b"hello knowflow") == [(1, "hello knowflow")]

def test_reject_unsupported_file():
    try:
        extract_text("archive.zip", b"not supported")
    except ValueError as exc:
        assert "Unsupported" in str(exc)
    else:
        raise AssertionError("Unsupported file should fail")
