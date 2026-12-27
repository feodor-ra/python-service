"""Health endpoints of the consumer process (same process as the subscriptions), built with
FastStream's own ASGI handlers: they read the resources the consumer lifespan published into the
application context, so no second application or lifespan is involved.

Liveness: the process answers. Readiness: broker ping + `SELECT 1` on the database, in parallel
under one deadline; 503 with the names of the failed checks otherwise. Readiness only REPORTS —
it never pauses the subscriptions.
"""

from http import HTTPStatus
from json import dumps
from typing import Annotated

from faststream import Context
from faststream.asgi import AsgiResponse, HttpHandler, get
from faststream.nats import NatsBroker
from sqlalchemy import text

from orders.dependencies.database import SESSION_FACTORY_CONTEXT_KEY
from orders.dependencies.faststream import BROKER_CONTEXT_KEY, READY_CONTEXT_KEY, SETTINGS_CONTEXT_KEY
from orders.domain.health import Probe, ProbeResult, run_probes
from orders.modules.database import AsyncSessionFactory
from orders.modules.settings import Settings

JSON_HEADERS = {"content-type": "application/json"}
IsReady = Annotated[bool, Context(READY_CONTEXT_KEY, default=False)]
ProbeSettings = Annotated[Settings | None, Context(SETTINGS_CONTEXT_KEY, default=None)]
ProbeFactory = Annotated[AsyncSessionFactory | None, Context(SESSION_FACTORY_CONTEXT_KEY, default=None)]
ProbeBroker = Annotated[NatsBroker | None, Context(BROKER_CONTEXT_KEY, default=None)]


async def check_database(session_factory: AsyncSessionFactory) -> None:
    async with session_factory() as session:
        await session.execute(text("SELECT 1"))


async def check_broker(broker: NatsBroker) -> None:
    if not await broker.ping(timeout=None):
        msg = "broker ping failed"
        raise RuntimeError(msg)


def _response(status: int, body: ProbeResult) -> AsgiResponse:
    return AsgiResponse(dumps(body).encode(), status, JSON_HEADERS)


def health_routes() -> list[tuple[str, HttpHandler]]:
    """`asgi_routes` for `AsgiFastStream`: liveness without dependencies, readiness with probes."""

    @get()
    async def live() -> AsgiResponse:  # ruff: ignore[unused-async]  # ASGI handler contract
        return _response(HTTPStatus.OK, {"status": "ok", "checks": []})

    @get()
    async def ready(
        is_ready: IsReady,
        settings: ProbeSettings,
        session_factory: ProbeFactory,
        broker: ProbeBroker,
    ) -> AsgiResponse:
        if not is_ready:
            return _response(
                HTTPStatus.SERVICE_UNAVAILABLE, {"status": "unavailable", "checks": [], "failed": ["lifecycle"]}
            )
        if settings is None:
            return _response(
                HTTPStatus.SERVICE_UNAVAILABLE, {"status": "unavailable", "checks": [], "failed": ["settings"]}
            )
        if broker is None:
            return _response(
                HTTPStatus.SERVICE_UNAVAILABLE, {"status": "unavailable", "checks": [], "failed": ["broker"]}
            )
        if session_factory is None:
            return _response(
                HTTPStatus.SERVICE_UNAVAILABLE, {"status": "unavailable", "checks": [], "failed": ["database"]}
            )
        probes: dict[str, Probe] = {
            "broker": lambda: check_broker(broker),
            "database": lambda: check_database(session_factory),
        }
        code, body = await run_probes(probes, settings.readiness_timeout_seconds)
        return _response(code, body)

    return [("/health/live", live), ("/health/ready", ready)]
