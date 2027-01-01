"""ORM models. Columns are declared inside `Annotated`: no assignment, no `relationship()`;
navigation goes through explicit `select`."""

from datetime import datetime
from typing import Annotated
from uuid import UUID, uuid4

from sqlalchemy import BigInteger, DateTime, String, func
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from orders.modules.database.utils import NAMING_CONVENTION

PrimaryKey = Annotated[UUID, mapped_column(primary_key=True, default=uuid4)]
CreatedAt = Annotated[datetime, mapped_column(DateTime(timezone=True), server_default=func.now())]


class Base(DeclarativeBase):
    metadata = NAMING_CONVENTION


class OrderRow(Base):
    __tablename__ = "orders"

    id: Mapped[PrimaryKey]
    user_id: Mapped[Annotated[str, mapped_column(String(64), index=True)]]
    amount: Mapped[Annotated[int, mapped_column(BigInteger)]]
    status: Mapped[Annotated[str, mapped_column(String(16), default="created")]]
    created_at: Mapped[CreatedAt]


class OutboxRow(Base):
    __tablename__ = "outbox"

    id: Mapped[PrimaryKey]
    event_type: Mapped[Annotated[str, mapped_column(String(64))]]
    payload: Mapped[Annotated[str, mapped_column(String)]]
    status: Mapped[Annotated[str, mapped_column(String(16), default="pending")]]
    attempts: Mapped[Annotated[int, mapped_column(BigInteger, default=0)]]
    created_at: Mapped[CreatedAt]
