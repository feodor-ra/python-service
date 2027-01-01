"""The session-factory lifespan dependency: with the database enabled it owns the engine from
start to finish; with it disabled it refuses loudly (entry points check `enable` first)."""

from collections.abc import Callable

import pytest
from sqlalchemy import event, text
from sqlalchemy.ext.asyncio import async_sessionmaker

from orders.domain.errors.configuration import DatabaseDisabledError
from orders.modules.settings import Disabled, Settings

from .database import provide_sessions


async def test_dependency_owns_the_engine_and_disposes_it_once(settings: Settings) -> None:
    disposed: list[object] = []
    async with provide_sessions(settings) as factory:
        assert isinstance(factory, async_sessionmaker)
        async with factory() as session:
            assert (await session.execute(text("SELECT 1"))).scalar_one() == 1
        event.listen(factory.kw["bind"].sync_engine, "engine_disposed", disposed.append)
    assert len(disposed) == 1


async def test_dependency_refuses_a_disabled_database(
    make_settings: Callable[..., Settings], disabled: Disabled
) -> None:
    with pytest.raises(DatabaseDisabledError):
        async with provide_sessions(make_settings(database=disabled)):
            pass
