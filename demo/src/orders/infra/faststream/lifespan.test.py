"""The REAL consumer lifespan, entered directly with a fake app (no broker involved): it publishes
the settings and the session factory into the app context and withdraws them on shutdown."""

from collections.abc import Callable

import pytest
from faststream.context import ContextRepo
from faststream.nats import NatsBroker
from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker

from orders.dependencies.faststream import consumer_lifespan
from orders.domain.errors.configuration import DatabaseDisabledError
from orders.modules.settings import Disabled, Settings


class FakeApp:
    """The only things the lifespan needs from the application: a context and its brokers. The
    broker is real but never started; the lifespan only publishes it into the context."""

    def __init__(self) -> None:
        self.context = ContextRepo()
        self.brokers: list[NatsBroker] = [NatsBroker()]


async def test_lifespan_publishes_resources_and_withdraws_them(
    override_settings: Callable[[Settings], Settings], settings: Settings
) -> None:
    override_settings(settings)
    app = FakeApp()
    async with consumer_lifespan(app.context, app.brokers[0]):
        assert isinstance(app.context.get("settings"), Settings)
        factory = app.context.get("session_factory")
        assert isinstance(factory, async_sessionmaker)
        async with factory() as session:
            assert (await session.execute(text("SELECT 1"))).scalar_one() == 1
        assert app.context.get("broker") is app.brokers[0]
        assert app.context.get("ready") is True  # readiness is published together with the resources
    assert all(app.context.get(key) is None for key in ("session_factory", "settings", "broker", "ready"))


async def test_lifespan_refuses_a_disabled_database(
    override_settings: Callable[[Settings], Settings], make_settings: Callable[..., Settings], disabled: Disabled
) -> None:
    override_settings(make_settings(database=disabled))
    app = FakeApp()
    with pytest.raises(DatabaseDisabledError):
        async with consumer_lifespan(app.context, app.brokers[0]):
            pass
    assert app.context.get("settings") is None
