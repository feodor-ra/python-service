"""Engine + session factory. Application code is portable across SQLite and PostgreSQL; the driver
is selected by narrowing the settings type. A PEP 695 `type` alias over a union is NOT a class:
match the concrete classes instead of `case DatabaseEnabled():`."""

from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from sqlalchemy import URL
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

from orders.modules.settings import DatabaseEnabled, PostgresDatabaseSettings, SQLiteDatabaseSettings

type AsyncSessionFactory = async_sessionmaker[AsyncSession]


def get_url(settings: DatabaseEnabled) -> URL:
    match settings:
        case SQLiteDatabaseSettings():
            return URL.create("sqlite+aiosqlite", database=str(settings.path))
        case PostgresDatabaseSettings():
            return URL.create(
                "postgresql+asyncpg",
                username=settings.user,
                password=settings.password.get_secret_value(),
                host=settings.host,
                port=settings.port,
                database=settings.name,
            )
        case _:
            # Unreachable by the `DatabaseEnabled` type; keeps the match exhaustive for the type checker.
            raise AssertionError(f"unknown database settings: {settings!r}")


@asynccontextmanager
async def open_session_factory(settings: DatabaseEnabled) -> AsyncGenerator[AsyncSessionFactory]:
    url = get_url(settings)
    # SQLite in-memory holds one connection per pool; StaticPool shares it so every session sees the same data.
    engine: AsyncEngine = create_async_engine(
        url, poolclass=StaticPool if make_url(url).database == ":memory:" else None
    )
    try:
        yield async_sessionmaker(engine, expire_on_commit=False)
    finally:
        await engine.dispose()


session_factory = open_session_factory  # kept for callers that used the old name
