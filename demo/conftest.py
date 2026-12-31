"""Shared test fixtures."""

from collections.abc import AsyncGenerator, Callable
from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest
from pydantic_settings import BaseSettings, PydanticBaseSettingsSource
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


class _TestSettings(Settings):
    @classmethod
    def settings_customise_sources(
        cls,
        settings_cls: type[BaseSettings],  # ruff: ignore[unused-class-method-parameter]
        init_settings: PydanticBaseSettingsSource,
        env_settings: PydanticBaseSettingsSource,  # ruff: ignore[unused-class-method-parameter]
        dotenv_settings: PydanticBaseSettingsSource,  # ruff: ignore[unused-class-method-parameter]
        file_secret_settings: PydanticBaseSettingsSource,  # ruff: ignore[unused-class-method-parameter]
    ) -> tuple[PydanticBaseSettingsSource, ...]:
        return (init_settings,)


@pytest.fixture(scope="session")
def make_settings() -> Callable[..., Settings]:
    def _make_settings(**overrides: Any) -> Settings:
        """A validated configuration built from the defaults' shape (no files, no env)."""
        data: dict[str, Any] = {
            "api": {"host": "127.0.0.1", "port": 8000},
            "database": {"enable": True, "type": "sqlite", "path": ":memory:"},
            "nats": {"enable": True, "url": "nats://127.0.0.1:4222"},
            "log_level": "info",
            "readiness_timeout": timedelta(seconds=2),
        }
        data.update(overrides)
        return _TestSettings.model_validate(data)

    return _make_settings


@pytest.fixture(scope="session")
def database_section() -> Callable[[str], Any]:
    def _database_section(kind: str) -> Any:
        match kind:
            case "disabled":
                return {"enable": False}
            case "postgres":
                return PostgresDatabaseSettings(
                    enable=True,
                    type="postgres",
                    host="db",
                    port=5432,
                    user="u",
                    password="p",  # ruff: ignore[hardcoded-password-argument]
                    name="n",
                )
            case _:
                return {"enable": True, "type": "sqlite", "path": ":memory:"}

    return _database_section


@pytest.fixture
def configuration_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Run with the reference default YAML in an isolated working directory."""
    defaults = Path(__file__).with_name("configuration.default.yaml")
    (tmp_path / defaults.name).write_bytes(defaults.read_bytes())
    monkeypatch.chdir(tmp_path)
    return tmp_path
