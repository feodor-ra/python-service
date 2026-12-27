"""Annotated aliases shared by several providers, assembled from the providers' own markers."""

from typing import Annotated

from fastapi import Depends
from faststream import Context

from orders.dependencies.database import SESSION_FACTORY_CONTEXT_KEY, provide_sessions
from orders.modules.database import AsyncSessionFactory

SessionFactory = Annotated[
    AsyncSessionFactory,
    Depends(provide_sessions, scope="lifespan"),
    Context(SESSION_FACTORY_CONTEXT_KEY),
]
