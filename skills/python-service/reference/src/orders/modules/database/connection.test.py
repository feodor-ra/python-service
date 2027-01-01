from pathlib import Path

import pytest

from orders.modules.settings import PostgresDatabaseSettings, SQLiteDatabaseSettings

from .connection import get_url


def test_sqlite_url_keeps_the_path(sqlite_settings: SQLiteDatabaseSettings) -> None:
    assert get_url(sqlite_settings).database == ":memory:"


def test_sqlite_url_for_a_file_path_keeps_the_path(file_sqlite_settings: SQLiteDatabaseSettings) -> None:
    assert get_url(file_sqlite_settings).database == str(file_sqlite_settings.path)


def test_postgres_url_keeps_password_out_of_the_default_rendering(postgres_settings: PostgresDatabaseSettings) -> None:
    url = get_url(postgres_settings)
    password = postgres_settings.password.get_secret_value()
    assert url.password == password
    assert url.render_as_string(hide_password=False) != url.render_as_string()
    assert password not in url.render_as_string()


def test_extra_fields_are_rejected() -> None:
    with pytest.raises(ValueError, match="extra_forbidden"):
        SQLiteDatabaseSettings(enable=True, type="sqlite", path=Path("x.db"), host="unexpected")  # ty: ignore[unknown-argument]


async def test_open_session_factory_creates_the_schema_only_in_memory(
    sqlite_settings: SQLiteDatabaseSettings, file_sqlite_settings: SQLiteDatabaseSettings
) -> None:
    """An in-memory database starts from the current metadata; a file keeps whatever migrations put there."""
    from sqlalchemy import inspect, text

    from orders.modules.database import open_session_factory

    async with open_session_factory(sqlite_settings) as factory, factory() as session:
        tables = await (await session.connection()).run_sync(lambda sync: inspect(sync).get_table_names())
        assert tables == ["orders", "outbox"]
    async with open_session_factory(file_sqlite_settings) as factory, factory() as session:
        assert (await session.execute(text("SELECT 1"))).scalar_one() == 1
        tables = await (await session.connection()).run_sync(lambda sync: inspect(sync).get_table_names())
        assert tables == []


def test_get_url_covers_every_driver_of_the_union(
    sqlite_settings: SQLiteDatabaseSettings, postgres_settings: PostgresDatabaseSettings
) -> None:
    drivers = [get_url(sqlite_settings), get_url(postgres_settings)]
    assert [url.drivername for url in drivers] == ["sqlite+aiosqlite", "postgresql+asyncpg"]


def test_unknown_database_settings_are_rejected_loudly() -> None:
    with pytest.raises(AssertionError, match="unknown database settings"):
        get_url({"type": "mysql"})  # type: ignore[arg-type]  # the wrong type is the point


def test_pool_class_shares_the_in_memory_connection_and_leaves_files_to_the_dialect(
    sqlite_settings: SQLiteDatabaseSettings,
    file_sqlite_settings: SQLiteDatabaseSettings,
    postgres_settings: PostgresDatabaseSettings,
) -> None:
    from sqlalchemy.pool import StaticPool

    from orders.modules.database.connection import get_pool_class

    assert get_pool_class(sqlite_settings) is StaticPool
    assert get_pool_class(file_sqlite_settings) is None
    assert get_pool_class(postgres_settings) is None
