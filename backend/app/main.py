import hashlib
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response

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
    docs_url=None if settings.is_production else "/docs",
    redoc_url=None if settings.is_production else "/redoc",
    openapi_url=None if settings.is_production else "/openapi.json",
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins,
    allow_credentials=False,
    allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
    max_age=600,
)

# Endpoint-specific limits are layered on top of a general API budget.
_ROUTE_LIMITS = {
    ("POST", "/api/auth/login"): (10, 60),
    ("POST", "/api/auth/register"): (5, 3600),
    ("POST", "/api/documents"): (20, 3600),
    ("POST", "/api/chat/stream"): (30, 60),
}


def apply_security_headers(response: Response, *, api_request: bool, production: bool) -> Response:
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
    response.headers.setdefault("Cross-Origin-Opener-Policy", "same-origin")
    response.headers.setdefault("Cross-Origin-Resource-Policy", "same-origin")
    response.headers.setdefault("X-DNS-Prefetch-Control", "off")
    response.headers.setdefault("Content-Security-Policy", (
        "default-src 'self'; "
        "base-uri 'self'; object-src 'none'; frame-ancestors 'none'; "
        "form-action 'self'; script-src 'self'; "
        "style-src 'self' 'unsafe-inline'; "
        "img-src 'self' data: https:; font-src 'self' data:; "
        "connect-src 'self'; upgrade-insecure-requests"
    ))
    if api_request:
        response.headers.setdefault("Cache-Control", "no-store")
        response.headers.setdefault("Pragma", "no-cache")
    if production:
        response.headers.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
    return response


@app.middleware("http")
async def add_security_and_rate_limit_headers(request: Request, call_next):
    path = request.url.path
    api_request = path.startswith("/api/")
    if api_request and path != "/api/health" and request.method != "OPTIONS":
        peer_ip = request.client.host if request.client else None
        remote = resolve_client_ip(
            peer_ip,
            request.headers.get("cf-connecting-ip"),
            request.headers.get("cf-ray"),
        )
        request.state.client_ip = remote
        # A shared API bucket protects read/write endpoints not covered by
        # narrower route-specific limits (including conversation operations).
        retry_after = rate_limiter.check(f"api:{remote}", limit=120, window_seconds=60)
        route_limit = _ROUTE_LIMITS.get((request.method, path))
        if retry_after is None and route_limit:
            count, window = route_limit
            retry_after = rate_limiter.check(f"route:{request.method}:{path}:{remote}", count, window)
        if retry_after is not None:
            response = JSONResponse(
                status_code=429,
                content={"detail": "Too many requests. Please wait before trying again."},
                headers={"Retry-After": str(retry_after)},
            )
            return apply_security_headers(response, api_request=True, production=settings.is_production)

        if request.method == "POST" and path in {"/api/chat/stream", "/api/documents"}:
            authorization = request.headers.get("authorization", "")
            token = authorization.removeprefix("Bearer ").strip()
            if token:
                token_key = hashlib.sha256(token.encode()).hexdigest()[:20]
                if path == "/api/chat/stream":
                    retry_after = rate_limiter.check(f"chat-token:{token_key}", 30, 60)
                else:
                    retry_after = rate_limiter.check(f"upload-token:{token_key}", 20, 3600)
                if retry_after is not None:
                    response = JSONResponse(
                        status_code=429,
                        content={"detail": "Too many requests. Please wait before trying again."},
                        headers={"Retry-After": str(retry_after)},
                    )
                    return apply_security_headers(response, api_request=True, production=settings.is_production)

    response = await call_next(request)
    return apply_security_headers(response, api_request=api_request, production=settings.is_production)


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
