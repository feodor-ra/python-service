"""Service tests: module-level functions called with an explicit in-memory session factory."""

import asyncio
import json

import pytest
from sqlalchemy import select

from orders.domain.errors.orders import UserSuspendedError
from orders.domain.orders import CreateOrderRequest, OrderCreatedEvent
from orders.modules.database import AsyncSessionFactory, OrderRow, OutboxRow

from .orders import create_order, handle_order_created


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


async def test_create_order_writes_order_and_outbox_in_one_transaction(
    session_factory: AsyncSessionFactory, create_order_request: CreateOrderRequest
) -> None:
    order = await create_order(create_order_request, session_factory)
    assert order.status == "created"
    outbox = await _outbox(session_factory)
    assert len(outbox) == 1
    assert json.loads(outbox[0].payload)["orderId"] == order.id  # camelCase on the wire


async def test_suspended_user_rolls_back_everything(
    session_factory: AsyncSessionFactory, suspended_order_request: CreateOrderRequest
) -> None:
    with pytest.raises(UserSuspendedError):
        await create_order(suspended_order_request, session_factory)
    assert await _outbox(session_factory) == []
    async with session_factory() as session:
        assert list((await session.scalars(select(OrderRow))).all()) == []


async def test_handler_processes_order_and_acks(
    session_factory: AsyncSessionFactory, persisted_order: OrderRow, event_for_persisted_order: OrderCreatedEvent
) -> None:
    ack = AckSpy()
    await handle_order_created(event_for_persisted_order, ack=ack, reject=_reject, session_factory=session_factory)

    async with session_factory() as session:
        status = await session.scalar(select(OrderRow.status).where(OrderRow.id == persisted_order.id))
    assert status == "processed"
    assert ack.calls == 1


async def test_redelivery_is_idempotent(
    session_factory: AsyncSessionFactory,
    event_for_persisted_order: OrderCreatedEvent,
    persisted_outbox_entry: OutboxRow,
) -> None:
    ack = AckSpy()
    await handle_order_created(event_for_persisted_order, ack=ack, reject=_reject, session_factory=session_factory)
    await handle_order_created(event_for_persisted_order, ack=ack, reject=_reject, session_factory=session_factory)

    assert ack.calls == 2
    (entry,) = await _outbox(session_factory)
    assert entry.id == persisted_outbox_entry.id
    assert entry.payload == persisted_outbox_entry.payload


async def test_unknown_order_is_rejected_and_never_acked(
    session_factory: AsyncSessionFactory, order_created_event: OrderCreatedEvent
) -> None:
    ack = AckSpy()
    rejected: list[str] = []

    async def reject(detail: str) -> None:
        rejected.append(detail)

    await handle_order_created(
        order_created_event,
        ack=ack,
        reject=reject,
        session_factory=session_factory,
    )
    assert ack.calls == 0
    assert rejected == [f"order {order_created_event.order_id} does not exist"]


def test_request_model_accepts_camel_case_and_forbids_extra() -> None:
    with pytest.raises(ValueError, match="extra_forbidden"):
        CreateOrderRequest.model_validate({"userId": "u", "amount": 1, "extra": 1})
    assert CreateOrderRequest.model_validate({"userId": "u", "amount": 1}).user_id == "u"


async def test_concurrent_deliveries_process_an_order_once(
    session_factory: AsyncSessionFactory, persisted_order: OrderRow, event_for_persisted_order: OrderCreatedEvent
) -> None:
    """Two deliveries of the same event in flight at once: both acknowledge, and the transition happens once."""
    acks = [AckSpy() for _ in range(2)]
    await asyncio.gather(
        *(
            handle_order_created(event_for_persisted_order, ack=ack, reject=_reject, session_factory=session_factory)
            for ack in acks
        )
    )
    assert [ack.calls for ack in acks] == [1, 1]

    async with session_factory() as session:
        status = await session.scalar(select(OrderRow.status).where(OrderRow.id == persisted_order.id))
    assert status == "processed"
