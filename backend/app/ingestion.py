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
        pages = [(i + 1, page.extract_text() or "") for i, page in enumerate(reader.pages)]
        if not any(len(text.strip()) >= 20 for _, text in pages):
            raise ValueError(
                "This PDF contains no selectable text. It may be scanned or image-only; OCR is required before it can be searched."
            )
        return pages
    if suffix == "docx":
        doc = DocxDocument(BytesIO(data))
        blocks = [p.text.strip() for p in doc.paragraphs if p.text.strip()]
        # Preserve table content instead of silently dropping it.
        for table in doc.tables:
            for row in table.rows:
                cells = [cell.text.strip() for cell in row.cells if cell.text.strip()]
                if cells:
                    blocks.append(" | ".join(cells))
        return [(1, "\n\n".join(blocks))]
    if suffix == "txt":
        return [(1, data.decode("utf-8-sig", errors="strict"))]
    raise ValueError("Unsupported file type.")


def _overlap_suffix(text: str, overlap: int) -> str:
    """Return a suffix made only of complete words, no longer than overlap."""
    if overlap <= 0:
        return ""
    words = text.split()
    selected = []
    length = 0
    for word in reversed(words):
        added = len(word) + (1 if selected else 0)
        if length + added > overlap:
            break
        selected.append(word)
        length += added
    return " ".join(reversed(selected))


def _split_long_text(text: str, size: int, overlap: int) -> list[str]:
    """Split oversized paragraphs on word boundaries with word-safe overlap."""
    remaining = " ".join(text.split())
    result = []
    while len(remaining) > size:
        boundary = remaining.rfind(" ", 0, size + 1)
        if boundary < size // 2:
            # An individual token is longer than the chunk budget; it must be
            # split as a last resort because there is no word boundary.
            boundary = size
        part = remaining[:boundary].strip()
        if part:
            result.append(part)
        desired_start = max(boundary - min(overlap, size // 2), 0)
        if desired_start == 0:
            next_start = boundary
        else:
            next_space = remaining.find(" ", desired_start)
            next_start = next_space + 1 if next_space >= 0 else boundary
            if next_start >= boundary:
                next_start = boundary
        remaining = remaining[next_start:].lstrip()
    if remaining:
        result.append(remaining)
    return result

def chunk_pages(pages: list[tuple[int, str]], size: int, overlap: int) -> list[tuple[int, str]]:
    if size < 100 or overlap < 0 or overlap >= size:
        raise ValueError("Invalid chunk size/overlap configuration.")
    chunks: list[tuple[int, str]] = []
    for page, raw in pages:
        normalized = raw.replace("\r\n", "\n").replace("\r", "\n")
        paragraphs = [" ".join(part.split()) for part in normalized.split("\n") if part.strip()]
        current = ""
        for paragraph in paragraphs:
            if len(paragraph) > size:
                if current:
                    chunks.append((page, current))
                    prefix = _overlap_suffix(current, min(overlap, size // 2))
                    if prefix:
                        first_capacity = size - len(prefix) - 1
                        parts = _split_long_text(paragraph, first_capacity, min(overlap, first_capacity // 2))
                        first_chunk = f"{prefix}\n{parts[0]}"
                        if len(parts) == 1:
                            current = first_chunk
                        else:
                            chunks.append((page, first_chunk))
                            chunks.extend((page, part) for part in parts[1:-1])
                            current = parts[-1]
                    else:
                        chunks.extend((page, part) for part in _split_long_text(paragraph, size, overlap))
                        current = ""
                else:
                    chunks.extend((page, part) for part in _split_long_text(paragraph, size, overlap))
                continue
            candidate = f"{current}\n{paragraph}".strip() if current else paragraph
            if current and len(candidate) > size:
                chunks.append((page, current))
                prefix = _overlap_suffix(current, min(overlap, size // 2))
                if prefix and len(prefix) + 1 + len(paragraph) > size:
                    first_capacity = size - len(prefix) - 1
                    parts = _split_long_text(paragraph, first_capacity, min(overlap, first_capacity // 2))
                    first_chunk = f"{prefix}\n{parts[0]}"
                    if len(parts) == 1:
                        current = first_chunk
                    else:
                        chunks.append((page, first_chunk))
                        chunks.extend((page, part) for part in parts[1:-1])
                        current = parts[-1]
                else:
                    current = f"{prefix}\n{paragraph}" if prefix else paragraph
            else:
                current = candidate
        if current:
            chunks.append((page, current))
    return chunks
