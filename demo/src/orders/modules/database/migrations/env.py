"""Alembic environment. May import CURRENT metadata (for `autogenerate`); never imports services."""

from asyncio import run

from alembic import context
from sqlalchemy import pool
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import async_engine_from_config

from orders.modules.database.connection import get_url
from orders.modules.database.models import Base
from orders.modules.settings import load_settings
from orders.modules.settings.settings import PostgresDatabaseSettings, SQLiteDatabaseSettings

config = context.config

target_metadata = Base.metadata


def _url() -> str:
    match load_settings().database:
        case SQLiteDatabaseSettings() | PostgresDatabaseSettings() as enabled:
            return get_url(enabled).render_as_string(hide_password=False)
    msg = "migrations need the database; enable it in the configuration"
    raise SystemExit(msg)


def run_migrations_offline() -> None:
    context.configure(
        url=_url(), target_metadata=target_metadata, literal_binds=True, dialect_opts={"paramstyle": "named"}
    )
    with context.begin_transaction():
        context.run_migrations()


def do_run_migrations(connection: Connection) -> None:
    context.configure(connection=connection, target_metadata=target_metadata)
    with context.begin_transaction():
        context.run_migrations()


async def run_async_migrations() -> None:
    connectable = async_engine_from_config(
        {"sqlalchemy.url": _url()},
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    async with connectable.connect() as connection:
        await connection.run_sync(do_run_migrations)
    await connectable.dispose()


def run_migrations_online() -> None:
    run(run_async_migrations())


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
