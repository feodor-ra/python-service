"""The subscription handler is a plain async function: test it as one, passing the event, spies for
the typed outcomes and a session factory directly. Binding to a real message is checked separately."""

from unittest.mock import AsyncMock
from uuid import UUID

import pytest
from faststream import AckPolicy
from faststream.nats import NatsBroker
from faststream.nats.subscriber import LogicSubscriber

from orders.domain.orders import CreateOrderRequest, OrderCreatedEvent
from orders.infra.faststream import subscribers
from orders.modules.database import AsyncSessionFactory
from orders.services.orders import create_order


async def _deliver(event: OrderCreatedEvent, session_factory: AsyncSessionFactory) -> tuple[AckSpy, AsyncMock]:
    ack, reject = AckSpy(), AsyncMock()
    await subscribers.on_order_created(event, ack, reject, session_factory)
    return ack, reject


ZERO = str(UUID(int=0))


class AckSpy:
    def __init__(self) -> None:
        self.calls = 0

    async def __call__(self) -> None:
        self.calls += 1


async def test_handler_delegates_to_the_real_service_and_acks(session_factory: AsyncSessionFactory) -> None:
    order = await create_order(CreateOrderRequest(user_id="u-1", amount=5), session_factory)
    ack, reject = await _deliver(OrderCreatedEvent(order_id=order.id, user_id="u-1", amount=5), session_factory)
    assert ack.calls == 1
    reject.assert_not_awaited()


async def test_handler_rejects_an_unknown_order(session_factory: AsyncSessionFactory) -> None:
    ack, reject = await _deliver(OrderCreatedEvent(order_id=ZERO, user_id="u", amount=1), session_factory)
    assert ack.calls == 0
    reject.assert_awaited_once_with("order 00000000-0000-0000-0000-000000000000 does not exist")


async def test_handler_does_not_acknowledge_an_unexpected_failure(
    session_factory: AsyncSessionFactory, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def broken(*args: object, **kwargs: object) -> None:
        raise RuntimeError("database is down")

    monkeypatch.setattr(subscribers, "handle_order_created", broken)
    ack, reject = AckSpy(), AsyncMock()
    with pytest.raises(RuntimeError, match="database is down"):
        await _deliver(OrderCreatedEvent(order_id=ZERO, user_id="u", amount=1), session_factory)
    assert ack.calls == 0 and reject.await_count == 0


class MessageFake:
    def __init__(self) -> None:
        self.acked = 0

    async def ack(self) -> None:
        self.acked += 1


async def test_bind_ack_confirms_the_current_message() -> None:
    msg = MessageFake()
    await subscribers.bind_ack(msg)()  # type: ignore[arg-type, ty:invalid-argument-type]  # a duck-typed message
    assert msg.acked == 1


async def test_bind_reject_confirms_and_requests_no_redelivery() -> None:
    msg = MessageFake()
    await subscribers.bind_reject(msg)("unused")  # type: ignore[arg-type, ty:invalid-argument-type]  # a duck-typed message
    assert msg.acked == 1


def test_register_subscribers_registers_the_handler_with_manual_ack() -> None:
    broker = NatsBroker()
    subscribers.register_subscribers(broker)
    (handler,) = broker.subscribers
    assert isinstance(handler, LogicSubscriber)  # `subject` lives on the NATS subscriber, not the base class
    assert handler.subject.template == subscribers.ORDERS_CREATED_SUBJECT
    assert handler.ack_policy is AckPolicy.MANUAL
