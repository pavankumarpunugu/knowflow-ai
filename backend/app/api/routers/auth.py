from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError

from ..deps import get_db, get_current_user
from ...models import User
from ...schemas import RegisterRequest, LoginRequest, TokenResponse, UserResponse
from ...security import hash_password, verify_password, create_access_token, password_hash_needs_upgrade
from ...rate_limit import (
    rate_limiter,
    login_email_rate_limit_key,
    login_failed_ip_rate_limit_key,
)

router = APIRouter()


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
def login(payload: LoginRequest, request: Request, db: Session = Depends(get_db)):
    email_key = login_email_rate_limit_key(payload.email)
    client_ip = getattr(request.state, "client_ip", None) or "unknown"
    pair_key = login_failed_ip_rate_limit_key(payload.email, client_ip)

    # A low per-email+IP threshold slows focused attacks without letting one
    # remote host lock the victim out from every other location. The higher
    # email-only ceiling is a distributed-attack backstop.
    retry_after = rate_limiter.retry_after(pair_key, limit=5, window_seconds=900)
    if retry_after is None:
        retry_after = rate_limiter.retry_after(email_key, limit=50, window_seconds=900)
    if retry_after is not None:
        raise HTTPException(
            status_code=429,
            detail="Too many failed login attempts. Please wait before trying again.",
            headers={"Retry-After": str(retry_after)},
        )

    user = db.scalar(select(User).where(User.email == payload.email.strip().casefold()))
    if not user or not verify_password(payload.password, user.password_hash):
        pair_retry = rate_limiter.check(pair_key, limit=5, window_seconds=900)
        email_retry = rate_limiter.check(email_key, limit=50, window_seconds=900)
        retry_after = pair_retry or email_retry
        if retry_after is not None:
            raise HTTPException(
                status_code=429,
                detail="Too many failed login attempts. Please wait before trying again.",
                headers={"Retry-After": str(retry_after)},
            )
        raise HTTPException(401, "Incorrect email or password.")

    rate_limiter.clear(pair_key)
    rate_limiter.clear(email_key)
    if password_hash_needs_upgrade(user.password_hash):
        user.password_hash = hash_password(payload.password)
        db.commit()
    return TokenResponse(access_token=create_access_token(user.id))


@router.get("/api/auth/me", response_model=UserResponse)
def me(user: User = Depends(get_current_user)):
    return UserResponse(id=user.id, email=user.email)
