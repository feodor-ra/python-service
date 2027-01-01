"""Bus subscription: a thin module-level function binding the current delivery to the typed
outcome callables the service expects. No business logic lives here.

Acknowledgement is MANUAL: the service chooses `ack` or `reject`; returning without either leaves
the message unacknowledged, as does an unexpected exception. In this demo the transport is Core
NATS, which does not provide durable redelivery; the outcome contract is exercised with spies.
"""

from typing import Annotated

from faststream import AckPolicy, Depends
from faststream.nats import NatsBroker, NatsMessage

from orders.dependencies.domain import SessionFactory
from orders.domain.orders import Ack, OrderCreatedEvent, Reject
from orders.services.orders import handle_order_created

ORDERS_CREATED_SUBJECT = "orders.created"


def bind_ack(msg: NatsMessage) -> Ack:
    """Confirm this delivery; the service calls it after the commit."""
    return msg.ack


def bind_reject(msg: NatsMessage) -> Reject:
    """Terminal for this delivery: acknowledge it; no further processing is requested."""

    async def reject(_detail: str) -> None:
        await msg.ack()

    return reject


AckDepends = Annotated[Ack, Depends(bind_ack)]
RejectDepends = Annotated[Reject, Depends(bind_reject)]


async def on_order_created(
    event: OrderCreatedEvent, ack: AckDepends, reject: RejectDepends, session_factory: SessionFactory
) -> None:
    await handle_order_created(event, ack=ack, reject=reject, session_factory=session_factory)


def register_subscribers(broker: NatsBroker) -> None:
    broker.subscriber(ORDERS_CREATED_SUBJECT, ack_policy=AckPolicy.MANUAL)(on_order_created)
