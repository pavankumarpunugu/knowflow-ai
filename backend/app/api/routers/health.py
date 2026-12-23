import logging
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select, text
from sqlalchemy.orm import Session
from ..deps import get_db, get_current_user
from ...models import User
from ...schemas import RegisterRequest, LoginRequest, TokenResponse, UserResponse
from ...security import hash_password, verify_password, create_access_token, password_hash_needs_upgrade
from sqlalchemy.exc import IntegrityError

logger = logging.getLogger(__name__)
router = APIRouter()

@router.get("/api/health")
def health(db: Session = Depends(get_db)):
    try:
        db.execute(text("SELECT 1"))
    except Exception:
        logger.exception("Health check failed: database is unavailable")
        raise HTTPException(503, "Database is temporarily unavailable.")
    return {"status": "ok", "service": "knowflow-api"}

@router.post("/api/auth/register", response_model=TokenResponse, status_code=201)
def register(payload: RegisterRequest, db: Session = Depends(get_db)):
    email = payload.email.lower()
    if db.scalar(select(User).where(User.email == email)):
        raise HTTPException(409, "An account with this email already exists.")
    user = User(email=email, password_hash=hash_password(payload.password))
    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "An account with this email already exists.")
    db.refresh(user)
    return TokenResponse(access_token=create_access_token(user.id))

@router.post("/api/auth/login", response_model=TokenResponse)
def login(payload: LoginRequest, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.email == payload.email.lower()))
    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(401, "Incorrect email or password.")
    from .security import password_hash_needs_upgrade
    if password_hash_needs_upgrade(user.password_hash):
        user.password_hash = hash_password(payload.password)
        db.commit()
    return TokenResponse(access_token=create_access_token(user.id))

@router.get("/api/auth/me", response_model=UserResponse)
def me(user: User = Depends(get_current_user)):
    return UserResponse(id=user.id, email=user.email)
