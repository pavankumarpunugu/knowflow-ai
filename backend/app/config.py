from functools import lru_cache
from pathlib import Path
from urllib.parse import urlsplit

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_env: str = "development"
    jwt_secret: str = "unsafe-development-secret-change-me"
    access_token_expire_minutes: int = 60
    database_url: str = "postgresql+psycopg://postgres:postgres@localhost:5432/knowflow"
    groq_api_key: str = ""
    groq_chat_model: str = "openai/gpt-oss-20b"
    embedding_model: str = "sentence-transformers/all-MiniLM-L6-v2"
    embedding_cache_dir: str = str(Path.home() / ".cache" / "fastembed")
    embedding_dimensions: int = 384
    chunk_size: int = 900
    chunk_overlap: int = 150
    max_upload_mb: int = 15
    cors_origins: str = "http://localhost:5173"
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    @model_validator(mode="after")
    def validate_runtime_settings(self):
        if not 5 <= self.access_token_expire_minutes <= 1440:
            raise ValueError("ACCESS_TOKEN_EXPIRE_MINUTES must be between 5 and 1440.")
        if self.chunk_size < 100 or self.chunk_overlap < 0 or self.chunk_overlap >= self.chunk_size:
            raise ValueError("CHUNK_OVERLAP must be non-negative and smaller than CHUNK_SIZE (at least 100).")
        if not 1 <= self.max_upload_mb <= 25:
            raise ValueError("MAX_UPLOAD_MB must be between 1 and 25.")
        if self.embedding_dimensions < 1:
            raise ValueError("EMBEDDING_DIMENSIONS must be positive.")
        if self.app_env.strip().lower() == "production":
            if (
                self.jwt_secret == "unsafe-development-secret-change-me"
                or len(self.jwt_secret) < 32
                or len(set(self.jwt_secret)) < 8
            ):
                raise ValueError("Production requires a high-entropy JWT_SECRET with at least 32 characters.")
            origins = self.allowed_origins
            if not origins:
                raise ValueError("Production requires at least one explicit HTTPS CORS origin.")
            for origin in origins:
                parsed = urlsplit(origin)
                if parsed.scheme != "https" or not parsed.netloc or parsed.path or parsed.query or parsed.fragment:
                    raise ValueError("Production CORS origins must be exact HTTPS origins without paths.")
                if parsed.username or parsed.password or origin == "*":
                    raise ValueError("Production CORS origins must not contain credentials or wildcards.")
        return self

    @property
    def allowed_origins(self) -> list[str]:
        return [origin.strip().rstrip("/") for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def is_production(self) -> bool:
        return self.app_env.strip().lower() == "production"


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
