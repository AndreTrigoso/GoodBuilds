"""Tests for production database URL normalization and auto-seed config."""

from __future__ import annotations

from app.config import normalize_database_url


def test_normalize_database_url_handles_render_postgres_and_sqlite_fallback():
    assert normalize_database_url(None) == "sqlite+aiosqlite:///./goodbuilds.db"
    assert normalize_database_url("") == "sqlite+aiosqlite:///./goodbuilds.db"
    assert normalize_database_url("   ") == "sqlite+aiosqlite:///./goodbuilds.db"

    assert (
        normalize_database_url("postgres://user:pass@host:5432/db")
        == "postgresql+asyncpg://user:pass@host:5432/db"
    )
    assert (
        normalize_database_url("postgresql://user:pass@host:5432/db?sslmode=require")
        == "postgresql+asyncpg://user:pass@host:5432/db?ssl=require"
    )
    assert (
        normalize_database_url("postgresql+asyncpg://user:pass@host:5432/db")
        == "postgresql+asyncpg://user:pass@host:5432/db"
    )
