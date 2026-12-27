from functools import lru_cache
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Centralized application settings loaded from environment variables."""

    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_env: Literal["development", "test", "production"] = "development"
    app_name: str = "Krikbuzz Live API"

    # MongoDB
    mongodb_uri: str = Field(..., description="MongoDB connection string (Atlas or replica set).")
    mongodb_db_name: str = Field(default="krikbuzz")

    # JWT
    jwt_secret: str = Field(..., min_length=16, description="Strong secret for signing JWT tokens.")
    jwt_algorithm: Literal["HS256", "HS384", "HS512"] = "HS256"
    access_token_expire_minutes: int = Field(default=60, ge=1, le=60 * 24 * 7)

    # Admin seed (optional during normal API operation; required for seed_admin CLI)
    admin_email: str | None = None
    admin_password: str | None = None
    admin_name: str | None = None

    # CORS
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    # Basic auth rate limiting (per-process sliding window)
    auth_rate_limit_max_attempts: int = Field(default=10, ge=1)
    auth_rate_limit_window_seconds: int = Field(default=60, ge=1)

    # Always-live cricket match simulator (Phase 3)
    simulator_enabled: bool = True
    simulator_interval_seconds: float = Field(default=2.5, gt=0.0, le=30.0)
    simulator_match_id: str = Field(default="demo", min_length=1)
    simulator_max_overs: int = Field(default=20, ge=1, le=50)
    simulator_random_seed: int | None = None

    # AI provider & chat moderation (Phase 6)
    gemini_api_key: str | None = None
    gemini_model: str = "gemini-3.5-flash-lite"
    ai_timeout_seconds: float = Field(default=5.0, gt=0.5, le=30.0)
    ai_max_concurrency: int = Field(default=8, ge=1, le=64)
    chat_rate_limit_max_attempts: int = Field(default=5, ge=1, le=100)
    chat_rate_limit_window_seconds: float = Field(default=10.0, gt=0.0, le=300.0)
    chat_moderation_policy_version: str = "v1"

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @field_validator("mongodb_db_name")
    @classmethod
    def validate_db_name(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("MONGODB_DB_NAME must not be empty.")
        return cleaned


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]
