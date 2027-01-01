"""Orders scenario.

Public functions are MODULE-LEVEL plain functions: they take Pydantic models, plain arguments and
the shared `SessionFactory` alias (annotated in `dependencies`), own their transaction, and never
import a provider — so the SAME function is registered as an HTTP route and as a bus handler.
Private helpers receive an ACTIVE session and never commit; their inputs and outputs stay inside
`services/`. Tests call the functions with an explicit session factory (the alias is just a type).
"""

from typing import Literal
from uuid import UUID

from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from orders.dependencies.domain import SessionFactory
from orders.domain.errors.orders import OrderNotFoundError, UserSuspendedError
from orders.domain.orders import Ack, CreateOrderRequest, OrderCreatedEvent, OrderResponse, Reject
from orders.modules.database.models import OrderRow, OutboxRow

OUTBOX_EVENT = "orders.created.v1"
CREATED = "created"
PROCESSED = "processed"


# ---- private: active session in, no commit out -----------------------------------------------
async def create_order(body: CreateOrderRequest, session_factory: SessionFactory) -> OrderResponse:
    """Create an order and record its event — one transaction, all or nothing."""
    async with session_factory.begin() as session:
        if _user_is_suspended(body.user_id):
            raise UserSuspendedError(f"user {body.user_id} is suspended")
        order = await _insert_order(body.user_id, body.amount, session)
        _add_outbox(OrderCreatedEvent(order_id=order.id, user_id=order.user_id, amount=order.amount), session)
        return order


async def handle_order_created(
    event: OrderCreatedEvent,
    *,
    ack: Ack,
    reject: Reject,
    session_factory: SessionFactory,
) -> None:
    """Idempotent handler: a redelivery finds the order already processed and only acknowledges.

    `ack` is a plain typed callable the provider binds to the current message; the service decides
    the outcome and confirms AFTER the commit, so a crash in between leads to a redelivery that the
    processed-check absorbs. An unknown order is rejected terminally; a transient failure is simply
    raised (`RetryError` subclasses) and leaves the message unacknowledged.
    """
    try:
        async with session_factory.begin() as session:
            await _transition_to_processed(UUID(event.order_id), session)
    except OrderNotFoundError as exc:
        await reject(exc.detail)
        return
    await ack()  # a fresh transition and a redelivery of an already processed order end the same way


# ---- private: active session in, no commit out -----------------------------------------------
def _user_is_suspended(user_id: str) -> bool:
    """Stand-in for a real lookup (the demo has no users table): the `!suspended` suffix marks one."""
    return user_id.endswith("!suspended")


async def _insert_order(user_id: str, amount: int, session: AsyncSession) -> OrderResponse:
    row = OrderRow(user_id=user_id, amount=amount)
    session.add(row)
    await session.flush()  # the row gets its id here; nothing is committed yet
    return OrderResponse(id=str(row.id), user_id=user_id, amount=amount, status=CREATED)


def _add_outbox(event: OrderCreatedEvent, session: AsyncSession) -> None:
    """Record the event in the same transaction as the change it reports (transactional outbox)."""
    session.add(OutboxRow(event_type=OUTBOX_EVENT, payload=event.model_dump_json(by_alias=True)))


async def _transition_to_processed(order_id: UUID, session: AsyncSession) -> Literal["processed", "already processed"]:
    """Flip `created -> processed` in ONE statement so concurrent deliveries cannot both observe `created`.

    The `WHERE status = CREATED` predicate is the idempotency guard: a second delivery updates zero rows
    and is reported as already processed. A plain `SELECT` followed by an `UPDATE` reads `created` twice
    under concurrent delivery and repeats the effect; the row-level condition closes that race.
    """
    changed = await session.scalar(
        update(OrderRow)
        .where(OrderRow.id == order_id, OrderRow.status == CREATED)
        .values(status=PROCESSED)
        .returning(OrderRow.id)
    )
    if changed is not None:
        return "processed"
    if await session.get(OrderRow, order_id) is None:
        raise OrderNotFoundError(f"order {order_id} does not exist")
    return "already processed"
