"""The consumer application factory and the end-to-end chain under an in-memory broker."""

from collections.abc import Callable
from typing import Annotated
from uuid import UUID

import pytest
from faststream import Depends
from faststream.nats import NatsBroker, TestNatsBroker
from faststream.nats.annotations import NatsMessage
from faststream.nats.subscriber import LogicSubscriber
from sqlalchemy import select

from orders.dependencies.database import SESSION_FACTORY_CONTEXT_KEY
from orders.domain.errors.configuration import DatabaseDisabledError
from orders.domain.orders import CreateOrderRequest, OrderCreatedEvent, OrderResponse
from orders.modules.database import AsyncSessionFactory, OrderRow
from orders.modules.settings import Disabled, Settings
from orders.services.orders import create_order

from . import subscribers
from .application import build_application


def test_factory_registers_the_subscription(settings: Settings) -> None:
    _, broker = build_application(settings, broker=NatsBroker())
    (handler,) = broker.subscribers
    assert isinstance(handler, LogicSubscriber)  # `subject` lives on the NATS subscriber, not the base class
    assert handler.subject.template == subscribers.ORDERS_CREATED_SUBJECT


def test_factory_refuses_a_disabled_nats(make_settings: Callable[..., Settings], disabled: Disabled) -> None:
    with pytest.raises(DatabaseDisabledError):
        build_application(make_settings(nats=disabled))


async def test_message_is_processed_by_the_real_handler_chain(
    session_factory: AsyncSessionFactory,
    monkeypatch: pytest.MonkeyPatch,
    settings: Settings,
    create_order_request: CreateOrderRequest,
    event_for_order: Callable[[OrderResponse], OrderCreatedEvent],
) -> None:
    order = await create_order(create_order_request, session_factory)
    acked: list[str] = []

    async def bind_ack(msg: NatsMessage) -> object:
        async def ack() -> None:
            acked.append("ack")

        return ack

    monkeypatch.setattr(subscribers, "bind_ack", bind_ack)
    monkeypatch.setattr(subscribers, "AckDepends", Annotated[object, Depends(bind_ack)])

    _, broker = build_application(settings, broker=NatsBroker())
    async with TestNatsBroker(broker) as br:
        br.context.set_global(SESSION_FACTORY_CONTEXT_KEY, session_factory)
        await br.publish(event_for_order(order), subscribers.ORDERS_CREATED_SUBJECT)
    async with session_factory() as session:
        assert await session.scalar(select(OrderRow.status).where(OrderRow.id == UUID(order.id))) == "processed"
    assert acked == ["ack"]
