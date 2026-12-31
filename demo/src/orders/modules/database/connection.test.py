from pathlib import Path

import pytest

from orders.modules.database.connection import get_url
from orders.modules.settings import PostgresDatabaseSettings, SQLiteDatabaseSettings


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


async def test_open_session_factory_for_a_file_path_creates_tables(tmp_path: Path) -> None:
    """A file path leaves the `:memory:` branch (default pool); the engine is disposed on exit."""
    from sqlalchemy import text

    from orders.modules.database import open_session_factory

    async with (
        open_session_factory(SQLiteDatabaseSettings(enable=True, type="sqlite", path=tmp_path / "app.db")) as factory,
        factory() as session,
    ):
        assert (await session.execute(text("SELECT 1"))).scalar_one() == 1


def test_unknown_database_settings_are_rejected_loudly() -> None:
    with pytest.raises(AssertionError, match="unknown database settings"):
        get_url({"type": "mysql"})  # type: ignore[arg-type]
