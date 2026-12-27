"""`orders serve`: run the HTTP provider under Uvicorn.

The entry point verifies that every integration this process needs is ENABLED before building
anything: a disabled mandatory integration is a configuration error, not a readiness state.
"""

from typing import Annotated

from typer import Option
from uvicorn import run

from orders.dependencies.settings import get_settings
from orders.infra.fastapi.application import build_application
from orders.modules.settings import Disabled

from .typer import app


@app.command()
def serve(debug: Annotated[bool, Option("--debug")] = False) -> None:
    settings = get_settings()
    if isinstance(settings.database, Disabled):
        msg = "`serve` needs the database: set database.enable=true"
        raise SystemExit(msg)
    run(
        build_application(settings, debug=debug),
        host=settings.api.host,
        port=settings.api.port,
        lifespan="on",
        log_config=None,
        proxy_headers=True,
        forwarded_allow_ips=settings.api.trusted_proxies or None,
    )
