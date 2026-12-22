from datetime import datetime, timedelta, timezone

import jwt
import pytest

from app.core.config import Settings
from app.core.rate_limit import SlidingWindowRateLimiter
from app.core.security import (
    create_access_token,
    decode_access_token,
    hash_password,
    verify_password,
)
from app.schemas.auth import normalize_email


@pytest.fixture
def unit_settings() -> Settings:
    return Settings(
        app_env="test",
        mongodb_uri="mongodb://127.0.0.1:27017/?replicaSet=rs0",
        mongodb_db_name="krikbuzz_unit",
        jwt_secret="unit-test-secret-key-at-least-32-chars",
        jwt_algorithm="HS256",
        access_token_expire_minutes=15,
    )


async def test_argon2_hash_and_verify() -> None:
    raw = "StrongPassword!123"
    hashed = await hash_password(raw)
    assert hashed != raw
    assert hashed.startswith("$argon2")
    assert await verify_password(raw, hashed) is True
    assert await verify_password("WrongPassword!123", hashed) is False


def test_jwt_roundtrip_and_expiry(unit_settings: Settings) -> None:
    token = create_access_token("user-123", unit_settings)
    claims = decode_access_token(token, unit_settings)
    assert claims["sub"] == "user-123"
    assert "iat" in claims
    assert "exp" in claims

    expired = jwt.encode(
        {
            "sub": "user-123",
            "iat": int((datetime.now(timezone.utc) - timedelta(hours=2)).timestamp()),
            "exp": int((datetime.now(timezone.utc) - timedelta(hours=1)).timestamp()),
        },
        unit_settings.jwt_secret,
        algorithm=unit_settings.jwt_algorithm,
    )
    with pytest.raises(jwt.ExpiredSignatureError):
        decode_access_token(expired, unit_settings)


def test_email_normalization() -> None:
    assert normalize_email("  Fan@Example.COM ") == "fan@example.com"


def test_sliding_window_rate_limiter() -> None:
    limiter = SlidingWindowRateLimiter(max_attempts=2, window_seconds=60)
    assert limiter.allow("login:127.0.0.1:a@b.com")[0] is True
    assert limiter.allow("login:127.0.0.1:a@b.com")[0] is True
    allowed, retry_after = limiter.allow("login:127.0.0.1:a@b.com")
    assert allowed is False
    assert retry_after >= 1
