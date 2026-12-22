import pytest
from passlib.context import CryptContext
from app.security import hash_password, verify_password, password_hash_needs_upgrade
from app.config import Settings


def test_new_password_hash_uses_pbkdf2_and_verifies():
    encoded = hash_password("correct horse battery staple")
    assert encoded.startswith("$pbkdf2-sha256$")
    assert verify_password("correct horse battery staple", encoded)
    assert not verify_password("incorrect password", encoded)


def test_long_unicode_password_is_supported_without_bcrypt_truncation():
    password = "🔐" * 40
    encoded = hash_password(password)
    assert verify_password(password, encoded)
    assert not verify_password(password[:-1], encoded)


def test_legacy_bcrypt_hash_remains_valid_and_is_marked_for_upgrade():
    legacy_context = CryptContext(schemes=["bcrypt"])
    legacy_hash = legacy_context.hash("legacy password")
    assert verify_password("legacy password", legacy_hash)
    assert password_hash_needs_upgrade(legacy_hash)


def test_production_rejects_default_or_short_jwt_secret():
    with pytest.raises(ValueError, match="Production requires"):
        Settings(app_env="production", jwt_secret="unsafe-development-secret-change-me")
    with pytest.raises(ValueError, match="Production requires"):
        Settings(app_env="production", jwt_secret="too-short")


def test_production_accepts_generated_secret_and_normalizes_cors_origins():
    settings = Settings(
        app_env="production",
        jwt_secret="a-generated-secret-with-more-than-32-characters",
        cors_origins="https://example.com/, https://app.example.com",
    )
    assert settings.allowed_origins == ["https://example.com", "https://app.example.com"]


def test_runtime_limits_are_validated():
    with pytest.raises(ValueError):
        Settings(chunk_size=100, chunk_overlap=100)
    with pytest.raises(ValueError):
        Settings(max_upload_mb=0)
