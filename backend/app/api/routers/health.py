import logging
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import text
from sqlalchemy.orm import Session
from ..deps import get_db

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
