from io import BytesIO
from zipfile import BadZipFile, ZipFile
from pypdf import PdfReader
from docx import Document as DocxDocument

def validate_upload(filename: str, data: bytes) -> None:
    suffix = filename.lower().rsplit(".", 1)[-1] if "." in filename else ""
    if not data:
        raise ValueError("The uploaded file is empty.")
    if suffix == "pdf":
        if not data.startswith(b"%PDF-"):
            raise ValueError("The file does not have a valid PDF signature.")
        return
    if suffix == "docx":
        try:
            with ZipFile(BytesIO(data)) as archive:
                names = archive.namelist()
                if "word/document.xml" not in names or len(names) > 5000:
                    raise ValueError("The DOCX file structure is invalid.")
                if sum(item.file_size for item in archive.infolist()) > 50 * 1024 * 1024:
                    raise ValueError("The DOCX expands beyond the safe processing limit.")
        except BadZipFile as exc:
            raise ValueError("The DOCX file is not a valid Office document.") from exc
        return
    if suffix == "txt":
        if b"\x00" in data:
            raise ValueError("Text files must not contain binary data.")
        return
    raise ValueError("Unsupported file type. Upload PDF, DOCX, or TXT.")

def extract_text(filename: str, data: bytes) -> list[tuple[int, str]]:
    validate_upload(filename, data)
    suffix = filename.lower().rsplit(".", 1)[-1] if "." in filename else ""
    if suffix == "pdf":
        reader = PdfReader(BytesIO(data), strict=True)
        if len(reader.pages) > 500:
            raise ValueError("PDF exceeds the 500-page processing limit.")
        return [(i + 1, page.extract_text() or "") for i, page in enumerate(reader.pages)]
    if suffix == "docx":
        doc = DocxDocument(BytesIO(data))
        return [(1, "\n".join(p.text for p in doc.paragraphs if p.text.strip()))]
    if suffix == "txt":
        return [(1, data.decode("utf-8-sig", errors="strict"))]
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
