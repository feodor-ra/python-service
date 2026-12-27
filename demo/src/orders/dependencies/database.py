"""Session factory: a resource with the application lifetime, owned by a lifespan dependency.

The FastAPI side opens it through `provide_sessions` (a `scope="lifespan"` dependency); the
FastStream side opens the same function inside the consumer lifespan and publishes the factory
into the application context. Both markers live in the ONE shared alias `SessionFactory`
(`dependencies.domain`), so a service function registers in both providers unchanged.
"""

from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from orders.dependencies.settings import SettingsDependency
from orders.domain.errors.configuration import DatabaseDisabledError
from orders.modules.database import AsyncSessionFactory, open_session_factory
from orders.modules.settings import Disabled

SESSION_FACTORY_CONTEXT_KEY = "session_factory"


@asynccontextmanager
async def provide_sessions(settings: SettingsDependency) -> AsyncGenerator[AsyncSessionFactory]:
    """Own the engine for the whole application lifetime."""
    database = settings.database
    if isinstance(database, Disabled):
        raise DatabaseDisabledError("Этот процесс требует базу данных")
    async with open_session_factory(database) as factory:
        yield factory
