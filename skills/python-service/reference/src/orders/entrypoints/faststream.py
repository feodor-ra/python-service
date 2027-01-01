"""`orders consume`: run the message consumer under Uvicorn.

The consumer is an ASGI application (subscriptions + health routes in one process). The broker
and the database must be enabled: a disabled mandatory integration is a configuration error,
reported BEFORE anything is opened.
"""

from uvicorn import run

from orders.dependencies.settings import get_settings
from orders.infra.faststream.application import build_application

from .typer import app


@app.command()
def consume() -> None:
    settings = get_settings()
    disabled = [
        name for name, section in (("database", settings.database), ("nats", settings.nats)) if not section.enable
    ]
    if disabled:
        msg = f"`consume` needs these integrations enabled: {', '.join(disabled)}"
        raise SystemExit(msg)
    application, _ = build_application(settings)
    run(application, host=settings.consumer.host, port=settings.consumer.port, lifespan="on", log_config=None)
