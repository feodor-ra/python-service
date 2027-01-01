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
    """Publish the resources and mark the process ready in one step; withdraw both on shutdown.

    Readiness is set HERE, not in an `after_startup` hook: FastStream signals the ASGI lifespan as
    started before `after_startup` runs, so a hook-based flag races the first readiness request.
    `on_shutdown` clears the flag before the broker drains; the `finally` guarantees it is cleared
    whatever the shutdown path.
    """
    async with provide_sessions(get_settings()) as factory:
        context.set_global(SETTINGS_CONTEXT_KEY, get_settings())
        context.set_global(SESSION_FACTORY_CONTEXT_KEY, factory)
        context.set_global(BROKER_CONTEXT_KEY, broker)
        context.set_global(READY_CONTEXT_KEY, v=True)
        try:
            yield
        finally:
            context.reset_global(READY_CONTEXT_KEY)
            context.reset_global(SETTINGS_CONTEXT_KEY)
            context.reset_global(SESSION_FACTORY_CONTEXT_KEY)
            context.reset_global(BROKER_CONTEXT_KEY)
