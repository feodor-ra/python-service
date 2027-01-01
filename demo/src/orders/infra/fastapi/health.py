"""Liveness and readiness.

Liveness answers without touching any integration. Readiness checks the enabled infrastructure
integrations this process uses, in parallel under one deadline; external HTTP integrations are
not probed. Readiness reports; it never pauses anything by itself.
"""

from datetime import timedelta

from fastapi import APIRouter, Response
from sqlalchemy import text

from orders.dependencies.domain import SessionFactory
from orders.dependencies.settings import SettingsDependency
from orders.domain.health import LivenessResult, Probe, ProbeResult, run_probes
from orders.modules.database import AsyncSessionFactory


async def check_database(session_factory: AsyncSessionFactory) -> None:
    async with session_factory() as session:
        await session.execute(text("SELECT 1"))


async def readiness(response: Response, deadline: timedelta, checks: dict[str, Probe]) -> ProbeResult:
    """Run the probes in parallel under one deadline; report 503 with the failed names."""
    code, body = await run_probes(checks, deadline)
    response.status_code = code
    return body


def build_health_router(*, database_enabled: bool) -> APIRouter:
    """Liveness has no dependencies; readiness probes the database through the shared alias when
    the database is enabled (the route then carries the dependency, as every database route does)."""
    router = APIRouter()

    @router.get("/health/live", summary="Liveness")
    async def live() -> LivenessResult:
        return LivenessResult(status="ok")

    if database_enabled:

        @router.get("/health/ready", summary="Readiness")
        async def ready_with_database(
            response: Response, settings: SettingsDependency, session_factory: SessionFactory
        ) -> ProbeResult:
            return await readiness(
                response, settings.readiness_timeout, {"database": lambda: check_database(session_factory)}
            )

    else:

        @router.get("/health/ready", summary="Readiness")
        async def ready_without_database(response: Response, settings: SettingsDependency) -> ProbeResult:
            return await readiness(response, settings.readiness_timeout, {})

    return router
