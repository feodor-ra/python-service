from pathlib import Path

import pytest

from orders.modules.settings import PostgresDatabaseSettings, SQLiteDatabaseSettings

from .connection import get_url


def test_sqlite_url_keeps_the_path() -> None:
    assert get_url(SQLiteDatabaseSettings(enable=True, type="sqlite", path=Path(":memory:"))).database == ":memory:"


def test_sqlite_url_for_a_file_path_keeps_the_path(tmp_path: Path) -> None:
    settings = SQLiteDatabaseSettings(enable=True, type="sqlite", path=tmp_path / "app.db")
    assert get_url(settings).database == str(tmp_path / "app.db")


def test_postgres_url_keeps_password_out_of_the_default_rendering() -> None:
    settings = PostgresDatabaseSettings(
        enable=True,
        type="postgres",
        host="db",
        port=5432,
        user="orders",
        password="secret",
        name="orders",  # fixture
    )
    url = get_url(settings)
    assert url.render_as_string(hide_password=False).endswith(":secret@db:5432/orders")
    assert "secret" not in url.render_as_string()


def test_extra_fields_are_rejected() -> None:
    with pytest.raises(ValueError, match="extra_forbidden"):
        SQLiteDatabaseSettings(enable=True, type="sqlite", path=Path("x.db"), host="unexpected")  # ty: ignore[unknown-argument]


def test_database_section_helper_covers_every_shape(database_section) -> None:
    assert database_section("disabled") == {"enable": False}
    assert isinstance(database_section("postgres"), PostgresDatabaseSettings)


async def test_open_session_factory_creates_the_schema_only_in_memory(tmp_path: Path) -> None:
    """An in-memory database starts from the current metadata; a file keeps whatever migrations put there."""
    from sqlalchemy import inspect, text

    from orders.modules.database import open_session_factory

    memory = SQLiteDatabaseSettings(enable=True, type="sqlite", path=Path(":memory:"))
    file = SQLiteDatabaseSettings(enable=True, type="sqlite", path=tmp_path / "app.db")
    async with open_session_factory(memory) as factory, factory() as session:
        tables = await (await session.connection()).run_sync(lambda sync: inspect(sync).get_table_names())
        assert tables == ["orders", "outbox"]
    async with open_session_factory(file) as factory, factory() as session:
        assert (await session.execute(text("SELECT 1"))).scalar_one() == 1
        tables = await (await session.connection()).run_sync(lambda sync: inspect(sync).get_table_names())
        assert tables == []


def test_get_url_covers_every_driver_of_the_union(database_section) -> None:
    sqlite = SQLiteDatabaseSettings(enable=True, type="sqlite", path=Path(":memory:"))
    drivers = [get_url(sqlite), get_url(database_section("postgres"))]
    assert [url.drivername for url in drivers] == ["sqlite+aiosqlite", "postgresql+asyncpg"]


def test_unknown_database_settings_are_rejected_loudly() -> None:
    with pytest.raises(AssertionError, match="unknown database settings"):
        get_url({"type": "mysql"})  # type: ignore[arg-type]  # the wrong type is the point


def test_pool_class_shares_the_in_memory_connection_and_leaves_files_to_the_dialect(
    tmp_path: Path, database_section
) -> None:
    from sqlalchemy.pool import StaticPool

    from orders.modules.database.connection import get_pool_class

    memory = SQLiteDatabaseSettings(enable=True, type="sqlite", path=Path(":memory:"))
    file = SQLiteDatabaseSettings(enable=True, type="sqlite", path=tmp_path / "app.db")
    assert get_pool_class(memory) is StaticPool
    assert get_pool_class(file) is None
    assert get_pool_class(database_section("postgres")) is None
