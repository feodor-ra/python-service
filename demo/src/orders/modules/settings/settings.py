"""Typed settings. The cascade is declared HERE, in `settings_customise_sources`:

    env > ./configure.yaml > packaged configure.default.yaml

Python fields are snake_case; YAML keys are camelCase; env variables are named exactly like the
YAML keys (`DATABASE__PORT`, `LOGLEVEL`) with `__` as the nesting delimiter — a variable named
after the field would lose to the alias coming from YAML. No defaults live here: they belong to
`configure.default.yaml`; an optional field is `| None = None` and nothing else.
"""

import typing
from importlib.resources import files
from pathlib import Path
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Discriminator, SecretStr, Tag, model_validator
from pydantic.alias_generators import to_camel
from pydantic_settings import (
    BaseSettings,
    EnvSettingsSource,
    PydanticBaseSettingsSource,
    SettingsConfigDict,
    YamlConfigSettingsSource,
)

from .base import Disabled, Integration

LOCAL_FILE = Path("configure.yaml")
PACKAGED_FILE = "configure.default.yaml"


class _AliasedEnvSource(EnvSettingsSource):
    """Env keys are spelled like the YAML keys (camelCase) BEFORE the merge.

    pydantic-settings merges sources by raw key. `EnvSettingsSource` derives keys from field NAMES
    (`logLevel` -> `log_level`), YAML carries the ALIAS (`logLevel`); after the merge pydantic accepts
    the alias and rejects/ignores the name, so an env override would silently lose to the file.
    Renaming the env keys to the aliases restores the documented priority (env first).
    Nested env keys keep the `__` delimiter: `ORDERS__DATABASE__PORT=5432`.
    """

    def __call__(self) -> dict[str, Any]:
        return _with_aliases(super().__call__(), (self.settings_cls,))


def _with_aliases(data: dict[str, Any], models: tuple[type[BaseModel], ...]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in data.items():
        field = next(
            (
                (alias if isinstance(alias, str) else name, field.annotation)
                for model in models
                for name, field in model.model_fields.items()
                if key in {name, field.alias, field.validation_alias}
                for alias in [field.alias or field.validation_alias or name]
            ),
            None,
        )
        if field is None:
            result[key] = value
            continue
        alias, annotation = field
        result[alias] = _with_aliases(value, _models_of(annotation)) if isinstance(value, dict) else value
    return result


def _models_of(annotation: object) -> tuple[type[BaseModel], ...]:
    """Concrete models inside an annotation (unions, Annotated and discriminated unions included)."""
    if isinstance(annotation, type) and issubclass(annotation, BaseModel):
        return (annotation,)
    args = typing.get_args(annotation)
    return tuple(model for arg in args for model in _models_of(arg))


class _LocalOverride(YamlConfigSettingsSource):
    """Optional: absent when the working directory has no `configure.yaml`."""

    def __init__(self, settings_cls: type[BaseSettings]) -> None:
        path = Path.cwd() / LOCAL_FILE
        super().__init__(settings_cls, yaml_file=str(path) if path.is_file() else None, yaml_file_encoding="utf-8")


class _PackagedDefaults(YamlConfigSettingsSource):
    def __init__(self, settings_cls: type[BaseSettings]) -> None:
        super().__init__(settings_cls, yaml_file=str(files("orders") / PACKAGED_FILE), yaml_file_encoding="utf-8")


_FALSE_SPELLINGS = frozenset({"false", "0", "off", "no"})
_TRUE_SPELLINGS = frozenset({"true", "1", "on", "yes"})


def _coerce_enable(value: object) -> bool | None:
    """`enable` as a real bool, or None when absent. Env variables arrive as strings; a discriminator
    and a `Literal[False]` both need the real value."""
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        if value.strip().lower() in _FALSE_SPELLINGS:
            return False
        if value.strip().lower() in _TRUE_SPELLINGS:
            return True
    return None


def _normalise_sections(data: dict[str, Any]) -> dict[str, Any]:
    """Make every integration section coherent after the sources merged by key.

    Sources deep-merge by key, so a disabled section still carries the defaults' fields and a
    section switched to another driver carries the previous driver's fields. Both would be
    rejected by the strict branches. This is the one place that knows a section can be switched
    off or re-typed: `enable` becomes a real bool; a DISABLED section is reduced to
    `{"enable": False}`; an enabled section keeps only the keys its `type` branch declares.
    """
    for value in data.values():
        if not isinstance(value, dict) or "enable" not in value:
            continue
        enabled = _coerce_enable(value["enable"])
        if enabled is None:
            continue
        if not enabled:
            value.clear()
            value["enable"] = False
            continue
        value["enable"] = True
        _drop_foreign_keys(value)
    return data


def _drop_foreign_keys(section: dict[str, Any]) -> None:
    """Keep only the keys the chosen `type` branch declares (sections without `type`: untouched)."""
    branch_type = section.get("type")
    if branch_type is None:
        return
    models: tuple[type[BaseModel], ...] = (SQLiteDatabaseSettings, PostgresDatabaseSettings)
    for model in models:
        if model.model_fields["type"].default == branch_type:
            allowed = set(model.model_fields)
            for key in list(section):
                if key not in allowed:
                    del section[key]
            return


def _by_enable(value: object) -> str:
    """Split off/on by `enable`; the enabled branch is then told apart by `type`."""
    return "off" if isinstance(value, dict) and _coerce_enable(value.get("enable")) is False else "on"


# ---- database: off, or one of the enabled shapes (sqlite for tests/local, postgres in production)
class _DatabaseOn(Integration[Literal[True]]):
    enable: Literal[True]


class SQLiteDatabaseSettings(_DatabaseOn):
    type: Literal["sqlite"] = "sqlite"
    path: Path


class PostgresDatabaseSettings(_DatabaseOn):
    type: Literal["postgres"] = "postgres"
    host: str
    port: int
    user: str
    password: SecretStr
    name: str


DatabaseSettings = Annotated[
    Annotated[Disabled, Tag("off")]
    | Annotated[Annotated[SQLiteDatabaseSettings | PostgresDatabaseSettings, Discriminator("type")], Tag("on")],
    Discriminator(_by_enable),
]

type DatabaseEnabled = SQLiteDatabaseSettings | PostgresDatabaseSettings


# ---- NATS: off, or on ------------------------------------------------------------------------
class NatsOn(Integration[Literal[True]]):
    enable: Literal[True]
    url: str


NatsSettings = Annotated[Disabled | NatsOn, Discriminator("enable")]


class APISettings(BaseModel):
    """HTTP listener of the service (host/port) and the proxies whose X-Forwarded-For is trusted."""

    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, extra="forbid")

    host: str
    port: int
    trusted_proxies: list[str] | None = None


class Settings(BaseSettings):
    """Whole-package settings; each entry point validates only the sections it uses."""

    model_config = SettingsConfigDict(
        alias_generator=to_camel,
        populate_by_name=True,
        extra="forbid",
        env_prefix="ORDERS__",  # every variable of this service starts with it: ORDERS__DATABASE__PORT
        env_nested_delimiter="__",
    )

    api: APISettings
    database: DatabaseSettings
    nats: NatsSettings
    log_level: str
    readiness_timeout_seconds: float

    @model_validator(mode="before")
    @classmethod
    def _normalise(cls, data: object) -> object:
        return _normalise_sections(data) if isinstance(data, dict) else data

    @classmethod
    def settings_customise_sources(
        cls,
        settings_cls: type[BaseSettings],
        init_settings: PydanticBaseSettingsSource,
        env_settings: PydanticBaseSettingsSource,  # ruff: ignore[unused-class-method-parameter]  # part of the pydantic-settings signature
        dotenv_settings: PydanticBaseSettingsSource,  # ruff: ignore[unused-class-method-parameter]
        file_secret_settings: PydanticBaseSettingsSource,  # ruff: ignore[unused-class-method-parameter]
    ) -> tuple[PydanticBaseSettingsSource, ...]:
        return (
            init_settings,  # tests pass explicit values
            _AliasedEnvSource(
                settings_cls, env_prefix=settings_cls.model_config.get("env_prefix"), env_nested_delimiter="__"
            ),
            _LocalOverride(settings_cls),
            _PackagedDefaults(settings_cls),
        )
