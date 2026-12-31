"""Root settings and the order of their sources."""

from datetime import timedelta
from pathlib import Path
from typing import Any, Literal

from pydantic import TypeAdapter, ValidationError
from pydantic_settings import (
    BaseSettings,
    DotEnvSettingsSource,
    EnvSettingsSource,
    PydanticBaseSettingsSource,
    SettingsConfigDict,
    YamlConfigSettingsSource,
)

from .api import APISettings
from .database import DatabaseSettings
from .nats import NATSSection

LOCAL_FILE = Path("configuration.yaml")
DEFAULT_FILE = Path("configuration.default.yaml")
_BOOL = TypeAdapter(bool)


class Settings(BaseSettings):
    """Validated configuration shared by the service's processes."""

    model_config = SettingsConfigDict(
        extra="forbid",
        env_prefix="ORDERS__",
        env_nested_delimiter="__",
        env_file=".env",
        env_file_encoding="utf-8",
    )

    api: APISettings
    database: DatabaseSettings
    nats: NATSSection
    log_level: Literal["debug", "info", "warning", "error", "critical"]
    readiness_timeout: timedelta

    @classmethod
    def settings_customise_sources(
        cls,
        settings_cls: type[BaseSettings],
        init_settings: PydanticBaseSettingsSource,
        env_settings: PydanticBaseSettingsSource,  # ruff: ignore[unused-class-method-parameter]  # replaced with subclasses below
        dotenv_settings: PydanticBaseSettingsSource,  # ruff: ignore[unused-class-method-parameter]  # replaced with subclasses below
        file_secret_settings: PydanticBaseSettingsSource,
    ) -> tuple[PydanticBaseSettingsSource, ...]:
        return (
            init_settings,
            _EnvSource(
                settings_cls,
                env_prefix=settings_cls.model_config.get("env_prefix"),
                env_nested_delimiter="__",
            ),
            _DotEnvSource(settings_cls, env_file=".env", env_file_encoding="utf-8"),
            YamlConfigSettingsSource(
                settings_cls, yaml_file=[DEFAULT_FILE, LOCAL_FILE], yaml_file_encoding="utf-8", deep_merge=True
            ),
            file_secret_settings,
        )


class _EnvSource(EnvSettingsSource):
    def __call__(self) -> dict[str, Any]:
        return _parse_bool_flags(super().__call__())


class _DotEnvSource(DotEnvSettingsSource):
    def __call__(self) -> dict[str, Any]:
        return _parse_bool_flags(super().__call__())


def _parse_bool_flags(source: dict[str, Any]) -> dict[str, Any]:
    """Env and dotenv sources leave nested leaves as strings; parse the flags a union needs."""
    for value in source.values():
        if isinstance(value, dict):
            match value:
                case {"enable": str() as flag}:
                    try:
                        value["enable"] = _BOOL.validate_python(flag)
                    except ValidationError:
                        value["enable"] = flag
    return source
