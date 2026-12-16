from functools import lru_cache  # USed to cache the results of the functions
from pathlib import Path
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    APP_NAME: str = "FinLedger"
    APP_VERSION: str = "0.1.0"
    ENVIRONMENT: str = "development"
    DEBUG: bool = False
    API_V1_PREFIX: str = "/api/v1"
    CORS_ORIGINS: list[str] = [
        "http://localhost:5173",
        "http://localhost:8081",
    ]

    DATABASE_URL: str
    TEST_DATABASE_URL: str | None = None
    REDIS_URL: str = "redis://localhost:6379/0"
    CELERY_BROKER_URL: str = "redis://localhost:6379/1"
    ANALYTICS_CACHE_TTL_SECONDS: int = Field(default=60, gt=0, le=3600)
    REDIS_SOCKET_TIMEOUT_SECONDS: float = Field(default=1.0, gt=0, le=10)
    STATEMENT_EXPORT_DIR: Path = BACKEND_DIR / "statement_exports"
    STATEMENT_EXPORT_RETENTION_DAYS: int = Field(default=7, gt=0, le=30)
    STATEMENT_EXPORT_MAX_ATTEMPTS: int = Field(default=4, gt=0, le=10)
    METRICS_BEARER_TOKEN: str | None = Field(default=None, min_length=32)

    @field_validator("METRICS_BEARER_TOKEN", mode="before")
    @classmethod
    def normalize_empty_metrics_token(cls, value: str | None) -> str | None:
        return None if value == "" else value

    model_config = SettingsConfigDict(
        env_file=BACKEND_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    JWT_SECRET_KEY: str
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30

    REFRESH_TOKEN_EXPIRE_DAYS: int = 7

    REFRESH_COOKIE_NAME: str = "finledger_refresh"
    REFRESH_COOKIE_SECURE: bool = False
    REFRESH_COOKIE_SAMESITE: Literal["lax", "strict", "none"] = "lax"
    REFRESH_COOKIE_PATH: str = "/api/v1/auth"

    CSRF_COOKIE_NAME: str = "finledger_csrf"
    CSRF_HEADER_NAME: str = "X-CSRF-Token"


"""
lru_cache is a decorator that caches the results of the function it decorates.
Which prevents us from repeatedly constructing the settings object.
"""


@lru_cache
def get_settings() -> Settings:
    # Settings values are loaded dynamically from environment variables.
    return Settings()  # type: ignore[call-arg]