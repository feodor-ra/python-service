"""Shared test fixtures."""

from collections.abc import AsyncGenerator, Callable
from pathlib import Path
from typing import Any

import pytest
from faker import Faker
from polyfactory.factories.base import BaseFactory
from sqlalchemy import URL
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

from factories.orders.domain.orders import CreateOrderRequestFactory, OrderCreatedEventFactory
from factories.orders.modules.database.models import OrderRowFactory, OutboxRowFactory
from factories.orders.modules.settings.base import DisabledFactory
from factories.orders.modules.settings.database import PostgresDatabaseSettingsFactory, SQLiteDatabaseSettingsFactory
from factories.orders.modules.settings.settings import SettingsFactory
from orders.domain.orders import CreateOrderRequest, OrderCreatedEvent, OrderResponse
from orders.modules.database import AsyncSessionFactory, Base, OrderRow, OutboxRow
from orders.modules.settings import (
    Disabled,
    PostgresDatabaseSettings,
    Settings,
    SQLiteDatabaseSettings,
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
def settings_factory() -> type[SettingsFactory]:
    return SettingsFactory


@pytest.fixture(scope="session")
def sqlite_settings_factory() -> type[SQLiteDatabaseSettingsFactory]:
    return SQLiteDatabaseSettingsFactory


@pytest.fixture(scope="session")
def postgres_settings_factory() -> type[PostgresDatabaseSettingsFactory]:
    return PostgresDatabaseSettingsFactory


@pytest.fixture(scope="session")
def disabled_factory() -> type[DisabledFactory]:
    return DisabledFactory


@pytest.fixture(scope="session")
def create_order_request_factory() -> type[CreateOrderRequestFactory]:
    return CreateOrderRequestFactory


@pytest.fixture(scope="session")
def order_created_event_factory() -> type[OrderCreatedEventFactory]:
    return OrderCreatedEventFactory


@pytest.fixture(scope="session")
def order_row_factory() -> type[OrderRowFactory]:
    return OrderRowFactory


@pytest.fixture(scope="session")
def outbox_row_factory() -> type[OutboxRowFactory]:
    return OutboxRowFactory


@pytest.fixture
async def persisted_order(
    session_factory: AsyncSessionFactory, order_row_factory: type[OrderRowFactory], faker: Faker
) -> OrderRow:
    """Commit a new order before the scenario opens its own session."""
    async with session_factory.begin() as session:
        factory = _with_faker(order_row_factory, faker, __async_session__=session)
        return await factory.create_async()


@pytest.fixture
def event_for_persisted_order(
    persisted_order: OrderRow, order_created_event_factory: type[OrderCreatedEventFactory], faker: Faker
) -> OrderCreatedEvent:
    return _with_faker(order_created_event_factory, faker).build(
        order_id=str(persisted_order.id), user_id=persisted_order.user_id, amount=persisted_order.amount
    )


@pytest.fixture
async def persisted_outbox_entry(
    session_factory: AsyncSessionFactory,
    outbox_row_factory: type[OutboxRowFactory],
    event_for_persisted_order: OrderCreatedEvent,
    faker: Faker,
) -> OutboxRow:
    async with session_factory.begin() as session:
        factory = _with_faker(outbox_row_factory, faker, __async_session__=session)
        return await factory.create_async(
            event_type="orders.created.v1", payload=event_for_persisted_order.model_dump_json(by_alias=True)
        )


@pytest.fixture
def make_settings(settings_factory: type[SettingsFactory], faker: Faker) -> Callable[..., Settings]:
    return _with_faker(settings_factory, faker).build


@pytest.fixture
def settings(make_settings: Callable[..., Settings]) -> Settings:
    return make_settings()


@pytest.fixture
def sqlite_settings(sqlite_settings_factory: type[SQLiteDatabaseSettingsFactory]) -> SQLiteDatabaseSettings:
    return sqlite_settings_factory.build()


@pytest.fixture
def file_sqlite_settings(
    sqlite_settings_factory: type[SQLiteDatabaseSettingsFactory], tmp_path: Path
) -> SQLiteDatabaseSettings:
    return sqlite_settings_factory.build(path=tmp_path / "app.db")


@pytest.fixture
def postgres_settings(
    postgres_settings_factory: type[PostgresDatabaseSettingsFactory], faker: Faker
) -> PostgresDatabaseSettings:
    return _with_faker(postgres_settings_factory, faker).build()


@pytest.fixture
def disabled(disabled_factory: type[DisabledFactory]) -> Disabled:
    return disabled_factory.build()


@pytest.fixture
def create_order_request(
    create_order_request_factory: type[CreateOrderRequestFactory], faker: Faker
) -> CreateOrderRequest:
    return _with_faker(create_order_request_factory, faker).build()


@pytest.fixture
def suspended_order_request(
    create_order_request_factory: type[CreateOrderRequestFactory], faker: Faker
) -> CreateOrderRequest:
    return _with_faker(create_order_request_factory, faker).build(user_id=f"{faker.user_name()}!suspended")


@pytest.fixture
def order_created_event(order_created_event_factory: type[OrderCreatedEventFactory], faker: Faker) -> OrderCreatedEvent:
    return _with_faker(order_created_event_factory, faker).build()


@pytest.fixture
def event_for_order(
    order_created_event_factory: type[OrderCreatedEventFactory], faker: Faker
) -> Callable[[OrderResponse], OrderCreatedEvent]:
    def build(order: OrderResponse) -> OrderCreatedEvent:
        return _with_faker(order_created_event_factory, faker).build(
            order_id=order.id, user_id=order.user_id, amount=order.amount
        )

    return build


@pytest.fixture
def configuration_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Run with the reference default YAML in an isolated working directory."""
    defaults = Path(__file__).with_name("configuration.default.yaml")
    (tmp_path / defaults.name).write_bytes(defaults.read_bytes())
    monkeypatch.chdir(tmp_path)
    return tmp_path


def _with_faker[T: BaseFactory[Any]](factory: type[T], faker: Faker, **config: Any) -> type[T]:
    return factory.create_factory(__faker__=faker, __random__=faker.random, **config)
