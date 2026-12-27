"""Lifespan resources for the consumer's ASGI application."""

from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from faststream.context import ContextRepo
from faststream.nats import NatsBroker

from orders.dependencies.database import SESSION_FACTORY_CONTEXT_KEY, provide_sessions
from orders.dependencies.settings import get_settings

SETTINGS_CONTEXT_KEY = "settings"
BROKER_CONTEXT_KEY = "broker"
READY_CONTEXT_KEY = "ready"


@asynccontextmanager
async def consumer_lifespan(context: ContextRepo, broker: NatsBroker) -> AsyncGenerator[None]:
    """Publish the database factory while the application is running; close it after the drain."""
    async with provide_sessions(get_settings()) as factory:
        context.set_global(SETTINGS_CONTEXT_KEY, get_settings())
        context.set_global(SESSION_FACTORY_CONTEXT_KEY, factory)
        context.set_global(BROKER_CONTEXT_KEY, broker)
        try:
            yield
        finally:
            context.reset_global(SETTINGS_CONTEXT_KEY)
            context.reset_global(SESSION_FACTORY_CONTEXT_KEY)
            context.reset_global(BROKER_CONTEXT_KEY)
