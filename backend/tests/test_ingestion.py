from io import BytesIO
from zipfile import ZipFile
import pytest
from docx import Document as DocxDocument
from pypdf import PdfReader, PdfWriter
from app.ingestion import chunk_pages, extract_text, validate_upload


def test_chunk_pages_creates_overlapping_chunks():
    chunks = chunk_pages([(1, "knowledge " * 160)], size=120, overlap=20)
    assert len(chunks) > 1
    assert all(page == 1 and content for page, content in chunks)


def test_chunk_pages_preserves_paragraph_boundaries_and_words():
    chunks = chunk_pages([(2, "First paragraph has useful facts.\n\nSecond paragraph has more useful facts.")], 100, 15)
    assert len(chunks) == 1
    assert "First paragraph" in chunks[0][1]
    assert "Second paragraph" in chunks[0][1]


def test_txt_extraction():
    assert extract_text("notes.txt", b"hello knowflow") == [(1, "hello knowflow")]


def test_reject_unsupported_file():
    with pytest.raises(ValueError, match="Unsupported"):
        extract_text("archive.zip", b"not supported")


def test_reject_fake_pdf():
    with pytest.raises(ValueError, match="signature"):
        validate_upload("fake.pdf", b"not really a pdf")


def test_pypdf_reader_parses_pdf_writer_output():
    output = BytesIO()
    writer = PdfWriter()
    writer.add_blank_page(width=72, height=72)
    writer.write(output)
    pdf_bytes = output.getvalue()
    validate_upload("blank.pdf", pdf_bytes)
    reader = PdfReader(BytesIO(pdf_bytes), strict=True)
    assert len(reader.pages) == 1


def test_reject_invalid_docx_archive():
    with pytest.raises(ValueError, match="valid Office"):
        validate_upload("fake.docx", b"not a zip archive")


def test_accept_minimal_docx_container():
    stream = BytesIO()
    with ZipFile(stream, "w") as archive:
        archive.writestr("word/document.xml", "<w:document/>")
    validate_upload("sample.docx", stream.getvalue())


def test_docx_tables_are_extracted():
    document = DocxDocument()
    table = document.add_table(rows=1, cols=2)
    table.cell(0, 0).text = "Revenue"
    table.cell(0, 1).text = "$500"
    stream = BytesIO()
    document.save(stream)
    extracted = extract_text("table.docx", stream.getvalue())
    assert "Revenue | $500" in extracted[0][1]


def test_chunk_pages_normalizes_real_newlines_and_preserves_paragraph_separators():
    chunks = chunk_pages([(1, "First paragraph.\r\n\r\nSecond paragraph.")], 200, 20)
    assert len(chunks) == 1
    assert chunks[0][1] == "First paragraph.\nSecond paragraph."


def test_chunk_pages_splits_paragraphs_without_joining_them_as_literal_escape_text():
    chunks = chunk_pages([(1, "A" * 65 + "\n\n" + "B" * 65)], 100, 10)
    assert len(chunks) == 2
    assert chunks[0][1] == "A" * 65
    assert chunks[1][1] == "B" * 65


def test_long_paragraph_with_high_overlap_always_makes_progress():
    chunks = chunk_pages([(1, "word " * 500)], size=100, overlap=99)
    assert len(chunks) > 1
    assert all(len(content) <= 100 for _, content in chunks)
    assert all(content for _, content in chunks)


def test_chunk_overlap_starts_and_ends_on_word_boundaries():
    words = [f"token{i}" for i in range(80)]
    chunks = [content.split() for _, content in chunk_pages([(1, " ".join(words))], 100, 20)]
    assert len(chunks) > 2
    assert all(len(" ".join(chunk)) <= 100 for chunk in chunks)
    for previous, current in zip(chunks, chunks[1:]):
        assert set(previous).intersection(current)
        assert all(word.startswith("token") and word[5:].isdigit() for word in current)


def test_paragraph_boundary_chunks_include_word_safe_overlap_when_it_fits():
    first = "alpha beta gamma delta epsilon zeta eta theta iota kappa"
    second = "lambda mu nu xi omicron pi rho sigma tau upsilon"
    chunks = chunk_pages([(1, first + "\n\n" + second)], size=100, overlap=20)
    assert len(chunks) == 2
    assert "theta iota kappa" in chunks[1][1]
    assert chunks[1][1].endswith(second)


def test_paragraph_overlap_is_preserved_when_following_paragraph_needs_splitting():
    first = " ".join(f"first{i}" for i in range(10))
    second = " ".join(f"second{i}" for i in range(11))
    chunks = [content for _, content in chunk_pages([(1, first + "\n\n" + second)], 100, 20)]
    assert len(chunks) >= 3
    assert chunks[0].split()[-3:] == chunks[1].split()[:3]
    assert set(chunks[1].split()).intersection(chunks[2].split())
    assert all(len(chunk) <= 100 for chunk in chunks)


def test_long_paragraph_keeps_overlap_with_previous_chunk():
    first = " ".join(f"first{i}" for i in range(10))
    long_paragraph = " ".join(f"long{i}" for i in range(30))
    chunks = [content for _, content in chunk_pages([(1, first + "\n\n" + long_paragraph)], 100, 20)]
    assert len(chunks) >= 3
    assert chunks[0].split()[-3:] == chunks[1].split()[:3]
    assert set(chunks[1].split()).intersection(chunks[2].split())
    assert all(len(chunk) <= 100 for chunk in chunks)
