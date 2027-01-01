"""Consumer health routes, exercised through the REAL `AsgiFastStream` application with its REAL
lifespan: the probes run against an in-memory SQLite database and a fake broker published the
same way production publishes them. The app is driven as an ASGI server would."""

import asyncio
from collections.abc import Callable
from datetime import timedelta
from json import loads
from typing import Any
from unittest.mock import AsyncMock

import pytest
from faststream.asgi import AsgiFastStream
from faststream.nats import NatsBroker

from orders.dependencies.database import SESSION_FACTORY_CONTEXT_KEY
from orders.dependencies.faststream import BROKER_CONTEXT_KEY, SETTINGS_CONTEXT_KEY
from orders.domain.errors.configuration import DatabaseDisabledError
from orders.modules.settings import Disabled, Settings

from .application import build_application
from .health import health_routes


def _broker(*, healthy: bool = True, slow: bool = False) -> NatsBroker:
    """A real broker (never connected) whose `ping` is replaced at the transport boundary."""

    async def ping(timeout: float | None) -> bool:  # ruff: ignore[async-function-with-timeout]  # the broker's signature
        if slow:
            await asyncio.sleep(10)
        return healthy

    broker = NatsBroker()
    broker.ping = ping
    broker.start = AsyncMock()
    broker.stop = AsyncMock()
    return broker


@pytest.fixture
def app(override_settings: Callable[[Settings], Settings], settings: Settings) -> AsgiFastStream:
    """A consumer app over the real lifespan; the broker's ping is replaced (no connection)."""
    override_settings(settings)
    app, _ = build_application(settings, broker=_broker())
    assert isinstance(app, AsgiFastStream)  # the factory returns `Unknown`: faststream's internals are untyped
    return app


async def _request(app: AsgiFastStream, path: str) -> tuple[int, dict[str, Any]]:
    sent: list[dict[str, Any]] = []

    async def receive():
        return {"type": "http.request", "body": b""}

    async def send(message):
        sent.append(message)

    await app({"type": "http", "path": path, "method": "GET", "headers": []}, receive, send)
    status = next(m["status"] for m in sent if m["type"] == "http.response.start")
    body = b"".join(m.get("body", b"") for m in sent if m["type"] == "http.response.body")
    return status, loads(body) if body else {}


def test_health_routes_are_bound_to_the_expected_paths() -> None:
    assert [path for path, _ in health_routes()] == ["/health/live", "/health/ready"]


async def test_liveness_answers_without_dependencies(app: AsgiFastStream) -> None:
    async with app.start_lifespan_context():  # the real lifespan publishes the resources
        assert await _request(app, "/health/live") == (200, {"status": "ok", "checks": []})


async def test_readiness_reports_broker_and_database(app: AsgiFastStream) -> None:
    async with app.start_lifespan_context():
        status, body = await _request(app, "/health/ready")
    assert status == 200
    assert body["checks"] == ["broker", "database"]


async def test_readiness_reports_a_failed_broker(
    override_settings: Callable[[Settings], Settings], settings: Settings
) -> None:
    override_settings(settings)
    app = build_application(settings, broker=_broker(healthy=False))[0]
    async with app.start_lifespan_context():
        status, body = await _request(app, "/health/ready")
    assert status == 503 and body["failed"] == ["broker"]


async def test_readiness_treats_a_timeout_as_failure(
    override_settings: Callable[[Settings], Settings], make_settings: Callable[..., Settings]
) -> None:
    settings = override_settings(make_settings(readiness_timeout=timedelta(milliseconds=50)))
    app = build_application(settings, broker=_broker(slow=True))[0]
    async with app.start_lifespan_context():
        status, body = await _request(app, "/health/ready")
    assert status == 503 and body["failed"] == ["broker"]


async def test_lifespan_rejects_a_disabled_database(
    override_settings: Callable[[Settings], Settings], make_settings: Callable[..., Settings], disabled: Disabled
) -> None:
    settings = override_settings(make_settings(database=disabled))
    app = build_application(settings, broker=_broker())[0]
    with pytest.raises(DatabaseDisabledError):
        async with app.start_lifespan_context():
            pass


async def test_ready_without_a_published_factory_is_unavailable(
    override_settings: Callable[[Settings], Settings], settings: Settings
) -> None:
    """A required resource disappearing is a readiness failure."""
    override_settings(settings)
    app = build_application(settings, broker=_broker())[0]
    async with app.start_lifespan_context():
        app.context.reset_global(SESSION_FACTORY_CONTEXT_KEY)  # as if no factory had been published
        assert await _request(app, "/health/ready") == (
            503,
            {"status": "unavailable", "checks": [], "failed": ["database"]},
        )


async def test_readiness_is_unavailable_before_start_and_after_stop(app: AsgiFastStream):
    assert (await _request(app, "/health/ready"))[0] == 503
    async with app.start_lifespan_context():
        assert (await _request(app, "/health/ready"))[0] == 200
    assert (await _request(app, "/health/ready"))[0] == 503


async def test_readiness_reports_a_missing_settings_resource(app: AsgiFastStream):
    async with app.start_lifespan_context():
        app.context.reset_global(SETTINGS_CONTEXT_KEY)
        status, body = await _request(app, "/health/ready")
    assert status == 503 and body["failed"] == ["settings"]


async def test_readiness_reports_a_missing_broker_resource(app: AsgiFastStream):
    async with app.start_lifespan_context():
        app.context.reset_global(BROKER_CONTEXT_KEY)
        status, body = await _request(app, "/health/ready")
    assert status == 503 and body["failed"] == ["broker"]
