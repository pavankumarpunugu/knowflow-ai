import json
from pathlib import Path
from fastapi import FastAPI, Depends, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.orm import Session
from ddgs import DDGS
import re
from .config import settings
from .database import get_db, initialize_database
from .models import User, Document, Chunk, Conversation, ChatMessage
from .schemas import RegisterRequest, LoginRequest, TokenResponse, UserResponse, DocumentResponse, AskRequest, ConversationCreate, ConversationRename
from .security import hash_password, verify_password, create_access_token, get_current_user
from .ingestion import extract_text, chunk_pages
from .ai import embed_texts, answer_stream
from .retrieval import retrieve

app = FastAPI(title="KnowFlow AI API", version="0.1.0", description="Source-grounded enterprise RAG assistant")
app.add_middleware(CORSMiddleware, allow_origins=settings.allowed_origins, allow_credentials=True, allow_methods=["*"], allow_headers=["*"])

@app.on_event("startup")
def startup():
    initialize_database()

@app.get("/api/health")
def health():
    return {"status": "ok", "service": "knowflow-api"}

@app.post("/api/auth/register", response_model=TokenResponse, status_code=201)
def register(payload: RegisterRequest, db: Session = Depends(get_db)):
    email = payload.email.lower()
    if db.scalar(select(User).where(User.email == email)):
        raise HTTPException(409, "An account with this email already exists.")
    user = User(email=email, password_hash=hash_password(payload.password))
    db.add(user)
    db.commit()
    db.refresh(user)
    return TokenResponse(access_token=create_access_token(user.id))

@app.post("/api/auth/login", response_model=TokenResponse)
def login(payload: LoginRequest, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.email == payload.email.lower()))
    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(401, "Incorrect email or password.")
    return TokenResponse(access_token=create_access_token(user.id))

@app.get("/api/auth/me", response_model=UserResponse)
def me(user: User = Depends(get_current_user)):
    return UserResponse(id=user.id, email=user.email)

@app.get("/api/documents", response_model=list[DocumentResponse])
def list_documents(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return list(db.scalars(select(Document).where(Document.owner_id == user.id).order_by(Document.created_at.desc())).all())

@app.post("/api/documents", response_model=DocumentResponse, status_code=201)
async def upload_document(file: UploadFile = File(...), user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    filename = (file.filename or "upload").replace("\\", "/").split("/")[-1]
    if not filename.lower().endswith((".pdf", ".docx", ".txt")):
        raise HTTPException(415, "Only PDF, DOCX, and TXT files are supported.")
    data = await file.read(settings.max_upload_mb * 1024 * 1024 + 1)
    if len(data) > settings.max_upload_mb * 1024 * 1024:
        raise HTTPException(413, f"File exceeds the {settings.max_upload_mb} MB limit.")
    try:
        pieces = chunk_pages(extract_text(filename, data), settings.chunk_size, settings.chunk_overlap)
        if not pieces:
            raise ValueError("No extractable text was found in this document.")
        vectors = []
        for start in range(0, len(pieces), 64):
            vectors.extend(embed_texts([piece for _, piece in pieces[start:start + 64]]))
    except (ValueError, RuntimeError) as exc:
        raise HTTPException(400, str(exc))
    except Exception as exc:
        raise HTTPException(502, f"Document processing failed: {str(exc)[:160]}")
    document = Document(owner_id=user.id, filename=filename, content_type=file.content_type or "application/octet-stream", chunk_count=len(pieces))
    db.add(document)
    db.flush()
    db.add_all([Chunk(document_id=document.id, chunk_index=i, page_number=page, content=piece, embedding=vector)
                for i, ((page, piece), vector) in enumerate(zip(pieces, vectors))])
    db.commit()
    db.refresh(document)
    return document

@app.delete("/api/documents/{document_id}", status_code=204)
def delete_document(document_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    document = db.scalar(select(Document).where(Document.id == document_id, Document.owner_id == user.id))
    if not document:
        raise HTTPException(404, "Document not found.")
    db.delete(document)
    db.commit()

@app.get("/api/conversations")
def list_conversations(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(Conversation).where(Conversation.owner_id == user.id).order_by(Conversation.updated_at.desc())).all()
    return [{"id": row.id, "title": row.title, "created_at": row.created_at, "updated_at": row.updated_at} for row in rows]

@app.post("/api/conversations", status_code=201)
def create_conversation(payload: ConversationCreate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    conversation = Conversation(owner_id=user.id, title=payload.title.strip() or "New chat")
    db.add(conversation)
    db.commit()
    db.refresh(conversation)
    return {"id": conversation.id, "title": conversation.title, "created_at": conversation.created_at, "updated_at": conversation.updated_at}

@app.get("/api/conversations/{conversation_id}")
def get_conversation(conversation_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    conversation = db.scalar(select(Conversation).where(Conversation.id == conversation_id, Conversation.owner_id == user.id))
    if not conversation:
        raise HTTPException(404, "Conversation not found.")
    messages = db.scalars(select(ChatMessage).where(ChatMessage.conversation_id == conversation.id).order_by(ChatMessage.created_at, ChatMessage.id)).all()
    return {"id": conversation.id, "title": conversation.title, "created_at": conversation.created_at, "updated_at": conversation.updated_at, "messages": [{"id": m.id, "role": m.role, "content": m.content, "sources": json.loads(m.sources_json or "[]"), "created_at": m.created_at} for m in messages]}

@app.patch("/api/conversations/{conversation_id}")
def rename_conversation(conversation_id: int, payload: ConversationRename, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    conversation = db.scalar(select(Conversation).where(Conversation.id == conversation_id, Conversation.owner_id == user.id))
    if not conversation:
        raise HTTPException(404, "Conversation not found.")
    conversation.title = payload.title.strip()
    db.commit()
    db.refresh(conversation)
    return {"id": conversation.id, "title": conversation.title, "created_at": conversation.created_at, "updated_at": conversation.updated_at}

@app.delete("/api/conversations/{conversation_id}", status_code=204)
def delete_conversation(conversation_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    conversation = db.scalar(select(Conversation).where(Conversation.id == conversation_id, Conversation.owner_id == user.id))
    if not conversation:
        raise HTTPException(404, "Conversation not found.")
    db.delete(conversation)
    db.commit()

def search_web(query: str, limit: int = 4):
    try:
        results = DDGS(timeout=6).text(query, max_results=limit)
        return [{"title": item.get("title", "Web result"), "url": item.get("href") or item.get("url"), "snippet": item.get("body", "")} for item in results if item.get("href") or item.get("url")]
    except Exception:
        return []

@app.post("/api/chat/stream")
def chat_stream(payload: AskRequest, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    try:
        conversation = None
        if payload.conversation_id is not None:
            conversation = db.scalar(select(Conversation).where(Conversation.id == payload.conversation_id, Conversation.owner_id == user.id))
            if not conversation:
                raise HTTPException(404, "Conversation not found.")
        else:
            conversation = Conversation(owner_id=user.id, title=payload.question.strip()[:72] or "New chat")
            db.add(conversation)
            db.flush()
        matches = retrieve(db, user.id, payload.question)
        web_results = search_web(payload.question)
        is_greeting = bool(re.fullmatch(r"(hi|hello|hey|good morning|good afternoon|good evening|how are you|thanks|thank you)[.!?\s]*", payload.question.strip().lower()))
        if not matches and not web_results and not is_greeting:
            raise HTTPException(503, "Neither indexed documents nor web search returned usable results. Please try again.")
        context_parts, sources, seen_chunks, seen_web_urls = [], [], set(), set()
        for match in matches:
            chunk_key = (match["document_id"], match["page_number"])
            if chunk_key in seen_chunks:
                continue
            seen_chunks.add(chunk_key)
            label = "S" + str(1 + sum(1 for source in sources if source["kind"] == "document"))
            context_parts.append(f"[{label}] DOCUMENT: {match['filename']} (page {match['page_number'] or 'n/a'}): {match['content']}")
            sources.append({"label": label, "kind": "document", "document": match["filename"], "page": match["page_number"], "document_id": match["document_id"]})
        for item in web_results:
            if item["url"] in seen_web_urls:
                continue
            seen_web_urls.add(item["url"])
            label = "W" + str(1 + sum(1 for source in sources if source["kind"] == "web"))
            context_parts.append(f"[{label}] WEB: {item['title']} | {item['url']} | {item['snippet']}")
            sources.append({"label": label, "kind": "web", "document": "Web result", "page": None, "document_id": 0, "title": item["title"], "url": item["url"], "snippet": item["snippet"]})
        db.add(ChatMessage(conversation_id=conversation.id, role="user", content=payload.question, sources_json="[]"))
        if conversation.title == "New chat":
            conversation.title = payload.question.strip()[:72] or "New chat"
        from datetime import datetime, timezone
        conversation.updated_at = datetime.now(timezone.utc)
        db.commit()
        conversation_id = conversation.id
        source_json = json.dumps(sources)
        stream = answer_stream(payload.question, "\n\n".join(context_parts))
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(502, f"Retrieval could not be completed: {str(exc)[:160]}")

    def events():
        yield "event: conversation\ndata: " + json.dumps({"conversation_id": conversation_id}) + "\n\n"
        answer_parts = []
        try:
            for event in stream:
                delta = event.choices[0].delta.content if event.choices else None
                if delta:
                    answer_parts.append(delta)
                    yield "data: " + json.dumps({"token": delta}) + "\n\n"
            answer_text = "".join(answer_parts)
            cited = set(re.findall(r"\b[SW]\d+\b", answer_text))
            cited_sources = [source for source in sources if source["label"] in cited]
            if not cited_sources:
                cited_sources = sources
            source_json = json.dumps(cited_sources)
            db.add(ChatMessage(conversation_id=conversation_id, role="assistant", content=answer_text, sources_json=source_json))
            db.commit()
            yield "event: sources\ndata: " + source_json + "\n\n"
            yield "event: done\ndata: {}\n\n"
        except Exception as exc:
            db.rollback()
            yield "event: error\ndata: " + json.dumps({"message": str(exc)[:160]}) + "\n\n"

    return StreamingResponse(events(), media_type="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})

static_dir = Path(__file__).resolve().parent.parent / "static"
if static_dir.exists():
    from fastapi.staticfiles import StaticFiles
    app.mount("/", StaticFiles(directory=static_dir, html=True), name="frontend")
