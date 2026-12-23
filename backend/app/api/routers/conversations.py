import json
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session
from ..deps import get_db, get_current_user
from ...models import Conversation, ChatMessage, User
from ...schemas import ConversationCreate, ConversationRename

router = APIRouter()

@router.get("/api/conversations")
def list_conversations(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(Conversation).where(Conversation.owner_id == user.id).order_by(Conversation.updated_at.desc())).all()
    return [{"id": row.id, "title": row.title, "created_at": row.created_at, "updated_at": row.updated_at} for row in rows]

@router.post("/api/conversations", status_code=201)
def create_conversation(payload: ConversationCreate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    conversation = Conversation(owner_id=user.id, title=payload.title.strip() or "New chat")
    db.add(conversation)
    db.commit()
    db.refresh(conversation)
    return {"id": conversation.id, "title": conversation.title, "created_at": conversation.created_at, "updated_at": conversation.updated_at}

@router.get("/api/conversations/{conversation_id}")
def get_conversation(conversation_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    conversation = db.scalar(select(Conversation).where(Conversation.id == conversation_id, Conversation.owner_id == user.id))
    if not conversation:
        raise HTTPException(404, "Conversation not found.")
    messages = db.scalars(select(ChatMessage).where(ChatMessage.conversation_id == conversation.id).order_by(ChatMessage.created_at, ChatMessage.id)).all()
    return {"id": conversation.id, "title": conversation.title, "created_at": conversation.created_at, "updated_at": conversation.updated_at, "messages": [{"id": m.id, "role": m.role, "content": m.content, "sources": json.loads(m.sources_json or "[]"), "created_at": m.created_at} for m in messages]}

@router.patch("/api/conversations/{conversation_id}")
def rename_conversation(conversation_id: int, payload: ConversationRename, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    conversation = db.scalar(select(Conversation).where(Conversation.id == conversation_id, Conversation.owner_id == user.id))
    if not conversation:
        raise HTTPException(404, "Conversation not found.")
    conversation.title = payload.title.strip()
    db.commit()
    db.refresh(conversation)
    return {"id": conversation.id, "title": conversation.title, "created_at": conversation.created_at, "updated_at": conversation.updated_at}

@router.delete("/api/conversations/{conversation_id}", status_code=204)
def delete_conversation(conversation_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    conversation = db.scalar(select(Conversation).where(Conversation.id == conversation_id, Conversation.owner_id == user.id))
    if not conversation:
        raise HTTPException(404, "Conversation not found.")
    db.delete(conversation)
    db.commit()
