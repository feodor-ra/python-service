"""Tests of the HTTP provider. The PRODUCTION factory is reused; the only substitution is the
resource: the lifespan dependency that owns the session factory is overridden with a
lifespan-scoped generator yielding an in-memory SQLite factory."""

from collections.abc import AsyncIterator, Callable

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import async_sessionmaker

from orders.dependencies.database import provide_sessions
from orders.dependencies.settings import get_settings
from orders.domain.orders import OrderResponse
from orders.modules.database import AsyncSessionFactory
from orders.modules.settings import Settings

from .application import build_application


def _override(factory: AsyncSessionFactory) -> Callable[[], AsyncIterator[AsyncSessionFactory]]:
    """The override VALUE is the dependency callable itself; FastAPI keeps the original scope."""

    async def _lifespan() -> AsyncIterator[AsyncSessionFactory]:
        yield factory

    return _lifespan


def _app(factory: AsyncSessionFactory | None, settings: Settings) -> FastAPI:
    app = build_application(settings)
    assert isinstance(app, FastAPI)  # relatively imported in a dotted test file: ty sees the factory as `Unknown`
    app.dependency_overrides[get_settings] = lambda: settings
    if factory is not None:
        app.dependency_overrides[provide_sessions] = _override(factory)
    return app


def test_create_order_returns_created_order(session_factory: AsyncSessionFactory, make_settings) -> None:
    settings = make_settings()
    with TestClient(_app(session_factory, settings)) as client:
        response = client.post("/v1/orders", json={"userId": "u-1", "amount": 5})
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["userId"] == "u-1" and body["amount"] == 5 and body["status"] == "created"
    assert OrderResponse.model_validate(body).id


def test_suspended_user_is_a_typed_422_with_code(session_factory: AsyncSessionFactory, make_settings) -> None:
    with TestClient(_app(session_factory, make_settings())) as client:
        response = client.post("/v1/orders", json={"userId": "u!suspended", "amount": 5})
    assert response.status_code == 422
    assert response.json()["code"] == "USER_SUSPENDED"


def test_openapi_declares_errors_from_auto(session_factory: AsyncSessionFactory, make_settings) -> None:
    with TestClient(_app(session_factory, make_settings())) as client:
        paths = client.get("/openapi.json").json()["paths"]
    assert {"201", "422"} <= set(paths["/v1/orders"]["post"]["responses"])


def test_liveness_has_no_dependencies(session_factory: AsyncSessionFactory, make_settings) -> None:
    with TestClient(_app(session_factory, make_settings())) as client:
        assert client.get("/health/live").json() == {"status": "ok"}


def test_readiness_checks_database(session_factory: AsyncSessionFactory, make_settings) -> None:
    with TestClient(_app(session_factory, make_settings())) as client:
        response = client.get("/health/ready")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "checks": ["database"]}


def test_readiness_fails_when_database_is_broken(make_settings) -> None:
    class BrokenEngine:
        def connect(self) -> object:
            msg = "database is down"
            raise RuntimeError(msg)

    broken = async_sessionmaker(BrokenEngine(), expire_on_commit=False)  # ty: ignore[invalid-argument-type]
    with TestClient(_app(broken, make_settings())) as client:
        response = client.get("/health/ready")
    assert response.status_code == 503
    assert response.json()["failed"] == ["database"]


def test_disabled_database_mounts_no_order_routes_and_is_ready_by_definition(make_settings, database_section) -> None:
    settings = make_settings(database=database_section("disabled"))
    with TestClient(_app(None, settings)) as client:
        assert client.get("/health/ready").json() == {"status": "ok", "checks": "none"}
        assert client.post("/v1/orders", json={"userId": "u", "amount": 1}).status_code == 404


@pytest.mark.parametrize("section", ["disabled", "postgres"])
def test_app_builds_for_every_database_shape(section: str, make_settings, database_section) -> None:
    assert build_application(make_settings(database=database_section(section))) is not None
