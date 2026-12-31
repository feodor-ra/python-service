"""Settings as THE lifespan dependency. Nothing is cached: an entry point reads the sources once,
the application lifespan reads them again when it starts."""

from typing import Annotated

from fastapi import Depends

from orders.modules.settings import Settings, load_settings


def get_settings() -> Settings:
    """Read the configured sources without caching."""
    return load_settings()


SettingsDependency = Annotated[Settings, Depends(get_settings, scope="lifespan")]
