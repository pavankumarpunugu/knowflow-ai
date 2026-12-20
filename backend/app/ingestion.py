from io import BytesIO
from pypdf import PdfReader
from docx import Document as DocxDocument

def extract_text(filename: str, data: bytes) -> list[tuple[int, str]]:
    suffix = filename.lower().rsplit(".", 1)[-1] if "." in filename else ""
    if suffix == "pdf":
        reader = PdfReader(BytesIO(data))
        return [(i + 1, page.extract_text() or "") for i, page in enumerate(reader.pages)]
    if suffix == "docx":
        doc = DocxDocument(BytesIO(data))
        return [(1, "\n".join(p.text for p in doc.paragraphs if p.text.strip()))]
    if suffix == "txt":
        return [(1, data.decode("utf-8-sig", errors="replace"))]
    raise ValueError("Unsupported file type. Upload PDF, DOCX, or TXT.")

def chunk_pages(pages: list[tuple[int, str]], size: int, overlap: int) -> list[tuple[int, str]]:
    if size < 100 or overlap < 0 or overlap >= size:
        raise ValueError("Invalid chunk size/overlap configuration.")
    chunks = []
    for page, raw in pages:
        content = " ".join(raw.split())
        start = 0
        while start < len(content):
            part = content[start:start + size].strip()
            if part:
                chunks.append((page, part))
            if start + size >= len(content):
                break
            start += size - overlap
    return chunks
