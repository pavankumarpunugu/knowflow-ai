import hashlib
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from .config import settings
from .database import initialize_database
from .rate_limit import rate_limiter, resolve_client_ip
from .api.routers.health import router as health_router, health
from .api.routers.auth import router as auth_router, register, login, me
from .api.routers.documents import router as documents_router, list_documents, upload_document, delete_document
from .api.routers.conversations import router as conversations_router, list_conversations, create_conversation, get_conversation, rename_conversation, delete_conversation
from .api.routers.chat import router as chat_router, chat_stream
from .services.web_search import search_web, _wikipedia_fallback


app = FastAPI(
    title="KnowFlow AI API",
    version="0.1.0",
    description="Source-grounded enterprise RAG assistant",
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

_RATE_LIMITS = {
    "/api/auth/login": (10, 60),
    "/api/auth/register": (5, 3600),
    "/api/chat/stream": (30, 60),
}


@app.middleware("http")
async def add_security_and_rate_limit_headers(request: Request, call_next):
    limit = _RATE_LIMITS.get(request.url.path) if request.method == "POST" else None
    if limit:
        count, window = limit
        peer_ip = request.client.host if request.client else None
        remote = resolve_client_ip(
            peer_ip,
            request.headers.get("cf-connecting-ip"),
            request.headers.get("cf-ray"),
        )

        # Enforce a network-origin bucket even for authenticated chat requests;
        # chat additionally retains its per-token bucket.
        retry_after = rate_limiter.check(f"ip:{request.url.path}:{remote}", count, window)
        if retry_after is not None:
            return JSONResponse(
                status_code=429,
                content={"detail": "Too many requests. Please wait before trying again."},
                headers={"Retry-After": str(retry_after)},
            )

        if request.url.path == "/api/chat/stream":
            authorization = request.headers.get("authorization", "")
            token = authorization.removeprefix("Bearer ").strip()
            if token:
                token_key = hashlib.sha256(token.encode()).hexdigest()[:20]
                retry_after = rate_limiter.check(f"chat-token:{token_key}", count, window)
                if retry_after is not None:
                    return JSONResponse(
                        status_code=429,
                        content={"detail": "Too many requests. Please wait before trying again."},
                        headers={"Retry-After": str(retry_after)},
                    )

    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
    if settings.app_env.strip().lower() == "production":
        response.headers.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
    return response


@app.on_event("startup")
def startup():
    initialize_database()


app.include_router(health_router)
app.include_router(auth_router)
app.include_router(documents_router)
app.include_router(conversations_router)
app.include_router(chat_router)

# Keep the existing static frontend hosting behavior.
static_dir = Path(__file__).resolve().parent.parent / "static"
if static_dir.exists():
    from fastapi.staticfiles import StaticFiles
    app.mount("/", StaticFiles(directory=static_dir, html=True), name="frontend")
