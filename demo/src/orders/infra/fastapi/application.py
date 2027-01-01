"""Application factory: settings in, ASGI app out. The SAME factory serves production and tests;
tests substitute resources through `dependency_overrides`, never by rebuilding the app."""

from importlib.metadata import version

from fastapi import Depends, FastAPI
from fastapi_typed_errors import BaseError, handle_base_error

from orders.dependencies.database import provide_sessions
from orders.dependencies.settings import get_settings
from orders.infra.fastapi.health import build_health_router
from orders.infra.fastapi.routes import build_version_routers
from orders.modules.settings import Settings


def build_application(settings: Settings, *, debug: bool = False) -> FastAPI:
    """Assemble the HTTP provider. Routes that need the database are mounted only when it is enabled."""
    dependencies = [Depends(get_settings, scope="lifespan")]
    if settings.database.enable:
        dependencies.append(Depends(provide_sessions, scope="lifespan"))
    app = FastAPI(title="orders", version=version("orders"), dependencies=dependencies)
    app.debug = debug
    app.add_exception_handler(BaseError, handle_base_error)
    app.include_router(build_health_router(database_enabled=settings.database.enable))
    if settings.database.enable:
        for prefix, router in build_version_routers().items():
            app.include_router(router, prefix=f"/{prefix}")
    return app
