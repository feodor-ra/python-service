"""Engine + session factory. Application code is portable across SQLite and PostgreSQL; the driver
is selected by narrowing the settings type. A PEP 695 `type` alias over a union is NOT a class:
match the concrete classes instead of `case DatabaseEnabled():`."""

from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from sqlalchemy import URL
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import Pool, StaticPool

from orders.modules.database.models import Base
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
    # Unreachable by the type (the match is exhaustive); guards callers that bypass it at runtime.
    raise AssertionError(f"unknown database settings: {settings!r}")


def is_in_memory(settings: DatabaseEnabled) -> bool:
    """SQLite `:memory:` is the one database that lives and dies with the process holding it."""
    return isinstance(settings, SQLiteDatabaseSettings) and str(settings.path) == ":memory:"


def get_pool_class(settings: DatabaseEnabled) -> type[Pool] | None:
    """SQLite in-memory holds one connection per pool; StaticPool shares it so every session sees
    the same data. Every other database uses the dialect's default pool."""
    return StaticPool if is_in_memory(settings) else None


@asynccontextmanager
async def open_session_factory(settings: DatabaseEnabled) -> AsyncGenerator[AsyncSessionFactory]:
    """Open the engine; an in-memory database gets its schema from the current metadata, because
    no migration can reach it: it is empty at every start and gone at every stop."""
    engine: AsyncEngine = create_async_engine(get_url(settings), poolclass=get_pool_class(settings))
    try:
        if is_in_memory(settings):
            async with engine.begin() as connection:
                await connection.run_sync(Base.metadata.create_all)
        yield async_sessionmaker(engine, expire_on_commit=False)
    finally:
        await engine.dispose()
