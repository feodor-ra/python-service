"""Consumer application factory: settings in, an ASGI application out.

`AsgiFastStream` hosts the broker runtime AND the health routes in ONE process (a standalone
consumer still has to answer liveness/readiness). Resources are published into the app context by
`consumer_lifespan`, from where subscribers and health routes read them through `Context(...)`.
Tests wrap the returned broker with `TestNatsBroker(broker)`.
"""

from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from faststream.asgi import AsgiFastStream
from faststream.context import ContextRepo
from faststream.nats import NatsBroker

from orders.dependencies.faststream import READY_CONTEXT_KEY, consumer_lifespan
from orders.domain.errors.configuration import DatabaseDisabledError
from orders.infra.faststream.health import health_routes
from orders.infra.faststream.subscribers import register_subscribers
from orders.modules.settings import Disabled, Settings

GRACEFUL_TIMEOUT_SECONDS = 10.0


def build_application(settings: Settings, *, broker: NatsBroker | None = None) -> tuple[AsgiFastStream, NatsBroker]:
    """Return the ASGI application and its broker. Tests pass a broker to wrap in memory."""
    if isinstance(settings.nats, Disabled):
        raise DatabaseDisabledError("Consumer требует NATS")
    actual = broker if broker is not None else NatsBroker(settings.nats.url, graceful_timeout=GRACEFUL_TIMEOUT_SECONDS)
    register_subscribers(actual)
    context = ContextRepo()

    @asynccontextmanager
    async def lifespan() -> AsyncGenerator[None]:
        async with consumer_lifespan(context, actual):
            yield

    def mark_ready() -> None:
        context.set_global(READY_CONTEXT_KEY, v=True)

    def mark_draining() -> None:
        context.reset_global(READY_CONTEXT_KEY)

    return AsgiFastStream(
        actual,
        asgi_routes=health_routes(),
        context=context,
        lifespan=lifespan,
        after_startup=[mark_ready],
        on_shutdown=[mark_draining],
    ), actual
