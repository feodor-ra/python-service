"""Settings as THE lifespan dependency. Nothing is cached: an entry point reads the cascade once,
the application lifespan reads it again when it starts."""

from typing import Annotated

from fastapi import Depends

from orders.modules.settings import Settings, load_settings


def get_settings() -> Settings:
    """Read the configuration cascade (env > ./configure.yaml > packaged configure.default.yaml)."""
    return load_settings()


SettingsDependency = Annotated[Settings, Depends(get_settings, scope="lifespan")]
