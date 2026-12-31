"""Shared test fixtures."""

from collections.abc import AsyncGenerator, Callable
from typing import Any

import pytest
from sqlalchemy import URL
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

from orders.modules.database import AsyncSessionFactory, Base
from orders.modules.settings import (
    PostgresDatabaseSettings,
    Settings,
)


@pytest.fixture
async def session_factory() -> AsyncGenerator[AsyncSessionFactory]:
    """An in-memory SQLite database with the application's schema."""
    engine = create_async_engine(URL.create("sqlite+aiosqlite", database=":memory:"), poolclass=StaticPool)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    try:
        yield async_sessionmaker(engine, expire_on_commit=False)
    finally:
        await engine.dispose()


@pytest.fixture
def override_settings(monkeypatch: pytest.MonkeyPatch) -> Callable[[Settings], Settings]:
    """Make every reader in the process (entry points, lifespans, dependencies) return `value`."""

    def _apply(value: Settings) -> Settings:
        monkeypatch.setattr("orders.dependencies.settings.load_settings", lambda: value)
        return value

    return _apply


@pytest.fixture(scope="session")
def make_settings() -> Callable[..., Settings]:
    def _make_settings(**overrides: Any) -> Settings:
        """A validated configuration built from the packaged defaults' shape (no files, no env)."""
        data: dict[str, Any] = {
            "api": {"host": "127.0.0.1", "port": 8000},
            "database": {"enable": True, "type": "sqlite", "path": ":memory:"},
            "nats": {"enable": True, "url": "nats://127.0.0.1:4222"},
            "logLevel": "info",
            "readinessTimeoutSeconds": 2.0,
        }
        data.update(overrides)
        return Settings.model_validate(data)

    return _make_settings


@pytest.fixture(scope="session")
def database_section() -> Callable[[str], Any]:
    def _database_section(kind: str) -> Any:
        match kind:
            case "disabled":
                return {"enable": False}
            case "postgres":
                return PostgresDatabaseSettings(enable=True, host="db", port=5432, user="u", password="p", name="n")  # ruff: ignore[hardcoded-password-argument]
            case _:
                return {"enable": True, "type": "sqlite", "path": ":memory:"}

    return _database_section
