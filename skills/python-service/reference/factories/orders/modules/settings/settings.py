from datetime import timedelta
from typing import override

from polyfactory.factories.pydantic_factory import ModelFactory
from pydantic_settings import BaseSettings, PydanticBaseSettingsSource

from orders.modules.settings import APISettings, NATSSettings, Settings, SQLiteDatabaseSettings

from .api import APISettingsFactory
from .database import SQLiteDatabaseSettingsFactory
from .nats import NATSSettingsFactory


class InitOnlySettings(Settings):
    """Validate generated fields without reading local configuration or environment variables."""

    @classmethod
    @override
    def settings_customise_sources(
        cls,
        settings_cls: type[BaseSettings],
        init_settings: PydanticBaseSettingsSource,
        env_settings: PydanticBaseSettingsSource,
        dotenv_settings: PydanticBaseSettingsSource,
        file_secret_settings: PydanticBaseSettingsSource,
    ) -> tuple[PydanticBaseSettingsSource, ...]:
        return (init_settings,)


class SettingsFactory(ModelFactory[InitOnlySettings]):
    readiness_timeout = timedelta(seconds=2)

    @classmethod
    def api(cls) -> APISettings:
        return APISettingsFactory.create_factory(__faker__=cls.__faker__, __random__=cls.__random__).build()

    @classmethod
    def database(cls) -> SQLiteDatabaseSettings:
        return SQLiteDatabaseSettingsFactory.build()

    @classmethod
    def nats(cls) -> NATSSettings:
        return NATSSettingsFactory.create_factory(__faker__=cls.__faker__, __random__=cls.__random__).build()
