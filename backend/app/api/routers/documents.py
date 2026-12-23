import logging
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from sqlalchemy import select
from sqlalchemy.orm import Session
from ..deps import get_db, get_current_user
from ...models import Document, Chunk, User
from ...schemas import DocumentResponse
from ...ingestion import extract_text, chunk_pages
from ...ai import embed_texts
from ...config import settings

logger = logging.getLogger(__name__)
MAX_DOCUMENT_CHUNKS = 5000
router = APIRouter()

@router.get("/api/documents", response_model=list[DocumentResponse])
def list_documents(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return list(db.scalars(select(Document).where(Document.owner_id == user.id).order_by(Document.created_at.desc())).all())

@router.post("/api/documents", response_model=DocumentResponse, status_code=201)
def upload_document(file: UploadFile = File(...), user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    filename = (file.filename or "upload").replace("\\", "/").split("/")[-1]
    if not filename.lower().endswith((".pdf", ".docx", ".txt")):
        raise HTTPException(415, "Only PDF, DOCX, and TXT files are supported.")
    data = file.file.read(settings.max_upload_mb * 1024 * 1024 + 1)
    if len(data) > settings.max_upload_mb * 1024 * 1024:
        raise HTTPException(413, f"File exceeds the {settings.max_upload_mb} MB limit.")
    try:
        pieces = chunk_pages(extract_text(filename, data), settings.chunk_size, settings.chunk_overlap)
        if not pieces:
            raise ValueError("No extractable text was found in this document.")
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    except Exception:
        logger.exception("Document extraction failed for user_id=%s", user.id)
        raise HTTPException(400, "The uploaded file could not be parsed. Check that it is a valid, readable PDF, DOCX, or TXT file.")
    if len(pieces) > MAX_DOCUMENT_CHUNKS:
        raise HTTPException(
            413,
            f"This document creates more than {MAX_DOCUMENT_CHUNKS} chunks. Split it into smaller files and upload them separately.",
        )
    try:
        vectors = []
        for start in range(0, len(pieces), 64):
            vectors.extend(embed_texts([piece for _, piece in pieces[start:start + 64]]))
        if len(vectors) != len(pieces):
            raise RuntimeError("The embedding model returned an incomplete vector set.")
        if any(len(vector) != settings.embedding_dimensions for vector in vectors):
            raise RuntimeError("The embedding model returned vectors with an unexpected dimension.")
    except Exception:
        logger.exception("Document embedding failed for user_id=%s", user.id)
        raise HTTPException(502, "The embedding model could not process this document. Please retry in a moment.")
    document = Document(
        owner_id=user.id,
        filename=filename[:255],
        content_type=(file.content_type or "application/octet-stream")[:120],
        chunk_count=len(pieces),
    )
    try:
        db.add(document)
        db.flush()
        db.add_all([
            Chunk(document_id=document.id, chunk_index=i, page_number=page, content=piece, embedding=vector)
            for i, ((page, piece), vector) in enumerate(zip(pieces, vectors))
        ])
        db.commit()
        db.refresh(document)
    except Exception:
        db.rollback()
        logger.exception("Document persistence failed for user_id=%s", user.id)
        raise HTTPException(500, "The document was processed but could not be saved. Please retry.")
    return document

@router.delete("/api/documents/{document_id}", status_code=204)
def delete_document(document_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    document = db.scalar(select(Document).where(Document.id == document_id, Document.owner_id == user.id))
    if not document:
        raise HTTPException(404, "Document not found.")
    db.delete(document)
    db.commit()
