"""Domain contracts of the orders scenario: inputs, outputs, protocol of the outcome."""

from collections.abc import Awaitable, Callable
from typing import Literal, Protocol

from pydantic import BaseModel, ConfigDict
from pydantic.alias_generators import to_camel


class RequestModel(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, extra="forbid")


class ResponseModel(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)


class CreateOrderRequest(RequestModel):
    user_id: str
    amount: int


class OrderResponse(ResponseModel):
    id: str
    user_id: str
    amount: int
    status: Literal["created", "processed"]


class OrderCreatedEvent(ResponseModel):
    """Wire model of the domain event (what travels through the bus and the outbox)."""

    order_id: str
    user_id: str
    amount: int


class OrderRepository(Protocol):
    async def create(self, user_id: str, amount: int) -> OrderResponse: ...

    async def processed_ids(self, order_id: str) -> bool: ...

    async def mark_processed(self, order_id: str) -> None: ...

    async def add_outbox(self, event: OrderCreatedEvent) -> None: ...


# ---- consumer outcome: the service decides; the provider binds these to the current message ----

Ack = Callable[[], Awaitable[None]]
"""Confirm the message. Call after the transaction has committed."""

Nack = Callable[[], Awaitable[None]]
"""Request redelivery. Call for transient failures the scenario does not retry itself."""

type Reject = Callable[[str], Awaitable[None]]
"""Abandon the message: no further delivery of this delivery attempt; use for an unrecoverable input."""
