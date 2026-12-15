"""Application settings loaded from environment variables."""

from functools import lru_cache
from pathlib import Path
from typing import Any

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_ROOT_ENV = Path(__file__).resolve().parents[2] / ".env"
_BACKEND_ENV = Path(__file__).resolve().parents[1] / ".env"

_DEFAULT_SQLITE_URL = "sqlite+aiosqlite:///./goodbuilds.db"


def normalize_database_url(raw_url: str | None) -> str:
    """Normalize DATABASE_URL for async SQLAlchemy (supports postgres://, postgresql://, or empty -> SQLite)."""
    if not raw_url or not raw_url.strip():
        return _DEFAULT_SQLITE_URL

    url = raw_url.strip()
    if url.startswith("postgres://"):
        url = "postgresql+asyncpg://" + url[len("postgres://") :]
    elif url.startswith("postgresql://"):
        url = "postgresql+asyncpg://" + url[len("postgresql://") :]

    # asyncpg expects `ssl=` instead of libpq's `sslmode=`
    if url.startswith("postgresql+asyncpg://") and "sslmode=" in url:
        url = url.replace("sslmode=", "ssl=")

    return url


class Settings(BaseSettings):
    """Typed application configuration."""

    model_config = SettingsConfigDict(
        env_file=(str(_ROOT_ENV), str(_BACKEND_ENV)),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "GoodBuilds API"
    app_version: str = "0.1.0"
    app_env: str = "development"

    database_url: str = _DEFAULT_SQLITE_URL
    redis_url: str = "redis://localhost:6379/0"
    auto_seed_demo: bool = True

    riot_api_key: str = ""
    default_region: str = "la2"

    ddragon_base_url: str = "https://ddragon.leagueoflegends.com"
    ddragon_cache_ttl_seconds: int = 43200  # 12 hours
    ddragon_timeout_seconds: float = 15.0

    cors_origins: str = "http://localhost:3000,http://localhost:5173,http://127.0.0.1:5173"
    pro_match_min_samples: int = 3
    pro_match_similarity_threshold: float = 0.70

    @field_validator("database_url", mode="before")
    @classmethod
    def _normalize_db_url(cls, value: Any) -> str:
        return normalize_database_url(value if isinstance(value, str) else None)

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
