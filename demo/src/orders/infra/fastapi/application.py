"""Application factory: settings in, ASGI app out. The SAME factory serves production and tests;
tests substitute resources through `dependency_overrides`, never by rebuilding the app."""

from fastapi import Depends, FastAPI
from fastapi_typed_errors import BaseError, handle_base_error

from orders.dependencies.database import provide_sessions
from orders.dependencies.settings import get_settings
from orders.infra.fastapi.health import build_health_router
from orders.infra.fastapi.routes import build_version_routers
from orders.modules.settings import Disabled, Settings


def build_application(settings: Settings, *, debug: bool = False) -> FastAPI:
    """Assemble the HTTP provider. Routes that need the database are mounted only when it is enabled."""
    dependencies = [Depends(get_settings, scope="lifespan")]
    if not isinstance(settings.database, Disabled):
        dependencies.append(Depends(provide_sessions, scope="lifespan"))
    app = FastAPI(title="orders", version="0.1.0", dependencies=dependencies)
    app.debug = debug
    app.add_exception_handler(BaseError, handle_base_error)
    app.include_router(build_health_router(database_enabled=not isinstance(settings.database, Disabled)))
    if not isinstance(settings.database, Disabled):
        for prefix, router in build_version_routers().items():
            app.include_router(router, prefix=f"/{prefix}")
    return app
