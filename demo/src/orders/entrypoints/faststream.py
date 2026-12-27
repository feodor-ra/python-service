"""`orders consume`: run the message consumer under Uvicorn.

The consumer is an ASGI application (subscriptions + health routes in one process). The broker
and the database must be enabled: a disabled mandatory integration is a configuration error,
reported BEFORE anything is opened.
"""

from uvicorn import run

from orders.dependencies.settings import get_settings
from orders.infra.faststream.application import build_application
from orders.modules.settings import Disabled

from .typer import app


@app.command()
def consume() -> None:
    settings = get_settings()
    disabled = [
        name
        for name, section in (("database", settings.database), ("nats", settings.nats))
        if isinstance(section, Disabled)
    ]
    if disabled:
        msg = f"`consume` needs these integrations enabled: {', '.join(disabled)}"
        raise SystemExit(msg)
    application, _ = build_application(settings)
    run(application, host=settings.api.host, port=settings.api.port, lifespan="on", log_config=None)
