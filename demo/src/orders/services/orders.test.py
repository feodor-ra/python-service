"""Service tests: module-level functions called with an explicit in-memory session factory."""

import json
from uuid import UUID

import pytest
from sqlalchemy import select

from orders.domain.errors.orders import UserSuspendedError
from orders.domain.orders import CreateOrderRequest, OrderCreatedEvent
from orders.modules.database import AsyncSessionFactory, OrderRow, OutboxRow
from orders.services.orders import create_order, handle_order_created


async def _reject(detail: str) -> None:
    pass


class AckSpy:
    def __init__(self) -> None:
        self.calls = 0

    async def __call__(self) -> None:
        self.calls += 1


async def _outbox(session_factory: AsyncSessionFactory) -> list[OutboxRow]:
    async with session_factory() as session:
        return list((await session.scalars(select(OutboxRow))).all())


async def test_create_order_writes_order_and_outbox_in_one_transaction(session_factory: AsyncSessionFactory) -> None:
    order = await create_order(CreateOrderRequest(user_id="u-1", amount=5), session_factory)
    assert order.status == "created"
    outbox = await _outbox(session_factory)
    assert len(outbox) == 1
    assert json.loads(outbox[0].payload)["orderId"] == order.id  # camelCase on the wire


async def test_suspended_user_rolls_back_everything(session_factory: AsyncSessionFactory) -> None:
    with pytest.raises(UserSuspendedError):
        await create_order(CreateOrderRequest(user_id="u!suspended", amount=5), session_factory)
    assert await _outbox(session_factory) == []
    async with session_factory() as session:
        assert list((await session.scalars(select(OrderRow))).all()) == []


async def test_handler_processes_once_and_acks_after_commit(session_factory: AsyncSessionFactory) -> None:
    order = await create_order(CreateOrderRequest(user_id="u-1", amount=5), session_factory)
    ack = AckSpy()
    await handle_order_created(
        OrderCreatedEvent(order_id=order.id, user_id="u-1", amount=5),
        ack=ack,
        reject=_reject,
        session_factory=session_factory,
    )
    async with session_factory() as session:
        assert await session.scalar(select(OrderRow.status).where(OrderRow.id == UUID(order.id))) == "processed"
    assert ack.calls == 1


async def test_redelivery_is_idempotent(session_factory: AsyncSessionFactory) -> None:
    order = await create_order(CreateOrderRequest(user_id="u-1", amount=5), session_factory)
    ack = AckSpy()
    event = OrderCreatedEvent(order_id=order.id, user_id="u-1", amount=5)
    await handle_order_created(event, ack=ack, reject=_reject, session_factory=session_factory)
    await handle_order_created(event, ack=ack, reject=_reject, session_factory=session_factory)
    assert ack.calls == 2
    assert len(await _outbox(session_factory)) == 1


async def test_unknown_order_is_rejected_and_never_acked(session_factory: AsyncSessionFactory) -> None:
    ack = AckSpy()
    rejected: list[str] = []

    async def reject(detail: str) -> None:
        rejected.append(detail)

    await handle_order_created(
        OrderCreatedEvent(order_id=str(UUID(int=0)), user_id="u-1", amount=5),
        ack=ack,
        reject=reject,
        session_factory=session_factory,
    )
    assert ack.calls == 0
    assert rejected == ["order 00000000-0000-0000-0000-000000000000 does not exist"]


def test_request_model_accepts_camel_case_and_forbids_extra() -> None:
    with pytest.raises(ValueError, match="extra_forbidden"):
        CreateOrderRequest.model_validate({"userId": "u", "amount": 1, "extra": 1})
    assert CreateOrderRequest.model_validate({"userId": "u", "amount": 1}).user_id == "u"
