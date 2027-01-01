# Settings, DI, and lifespan

## One loader, two reads, one dependency

The entrypoint calls a plain synchronous loader in `dependencies/settings.py` first to select roles, check required integrations, and obtain startup arguments. It passes settings to `infra/<provider>/application.py`. At startup, the framework calls **the same function** as a lifespan dependency and shares this second value within that lifespan. Keep settings scoped to the lifespan rather than a process cache or per-request dependency. Let the framework manage async generators; settings without cleanup do not need `yield`.

```python
# dependencies/settings.py
from typing import Annotated

from fastapi import Depends

from example.modules.settings import Settings, load_settings


def get_settings() -> Settings:
    return load_settings()


SettingsDependency = Annotated[Settings, Depends(get_settings, scope="lifespan")]
```

```python
# dependencies/database.py
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from example.dependencies.settings import SettingsDependency
from example.domain.errors.configuration import DatabaseDisabledError
from example.modules.database import AsyncSessionFactory, open_session_factory


@asynccontextmanager
async def provide_sessions(settings: SettingsDependency) -> AsyncGenerator[AsyncSessionFactory]:
    database = settings.database
    if not database.enable:
        raise DatabaseDisabledError("This provider requires a database")
    async with open_session_factory(database) as factory:
        yield factory
```

`provide_sessions` owns the session factory, not a session. For resources needed before any request, register the same callable at the root FastAPI app with `Depends(provide_sessions, scope="lifespan")`. Its dependencies also use `scope="lifespan"`. Annotate every `@asynccontextmanager` with `AsyncGenerator[Yielded]`, never `AsyncIterator`: FastAPI inspects the return annotation to decide whether to enter the dependency as a context manager, and `AsyncIterator` makes it fail at startup with `TypeError: '_AsyncGeneratorContextManager' object is not an async iterator` on the versions this standard locks. The runnable reference uses `AsyncGenerator` throughout; see [database dependencies](../reference/src/orders/dependencies/database.py). Use `T | None` for genuinely optional resources and check required aliases to guarantee `T` rather than hiding `None` with annotations. Liveness does not request optional resources.

In FastStream, open resources in the lifespan from `dependencies/<provider>/`: call `get_settings()` once on entry and pass the result to factories. Publish app-local resources to its context before subscriptions start; remove them on exit and close them in reverse order with `async with` or `AsyncExitStack`. Keep the database open until active handlers stop. Settings-only CLI commands have no second read without a lifespan. Keep files and env stable across both startup reads; if a required component changes, recheck its invariant when opening the resource rather than running with incomplete configuration.

In tests, pass test settings to the app factory and set `app.dependency_overrides[get_settings] = fixture_callable` before `with TestClient(app)`. Both key and value are callables, not `Depends` objects. Reuse the same app factory and fixtures without global holders.

## Shared resource across providers

Keep provider-local aliases with their DI. If HTTP and the consumer share a resource, export one alias from `dependencies/domain.py`:

```python
from typing import Annotated

from fastapi import Depends
from faststream import Context

from example.dependencies.database import provide_sessions
from example.modules.database import AsyncSessionFactory

SessionFactory = Annotated[
    AsyncSessionFactory,
    Depends(provide_sessions, scope="lifespan"),
    Context("session_factory"),
]
```

`Context` is metadata, not a value to return from a dependency. Each provider resolves its marker. A service declares `session_factory: SessionFactory`; a direct caller passes the `async_sessionmaker` normally. On locked versions, test calls and public schemas with both markers. If a provider cannot resolve the shared alias, use an explicit transport entrypoint that receives its own DI value and forwards it to the service function unchanged in type. Prefer this to generated annotations, business-function factories, container patches, or domain adapters.

## Settings sources

`Settings` extends `BaseSettings`. Load trusted configuration via `Settings.model_validate({})`. Precedence: **init arguments → env → `.env` → `configuration.yaml` → `configuration.default.yaml` → file secrets → model defaults**. Preserve `init_settings` and `file_secret_settings`; use standard env and dotenv sources with targeted [enable flag adaptation](#models-and-enable-flags). The library adds model defaults and reads file secrets when a secrets directory is configured.

Use one `YamlConfigSettingsSource` with `yaml_file=[DEFAULT_FILE, LOCAL_FILE]` and `deep_merge=True`: the last file wins within this source. Resolve files from the working directory. Track `configuration.default.yaml` for development and CI, with working defaults requiring no secrets or external services (SQLite `:memory:`, other integrations disabled). Only the development image includes it; see [wheel and container](tooling.md#wheel-and-container). Ignore `.env` and `configuration.yaml` in Git. Provide config files in the working directory of an installed wheel, not inside the package.

Use `snake_case` in models and YAML; use the same field names in env with a service prefix and `__` nesting, e.g. `ORDERS__API__PORT`. Test precedence on nested fields. Built-in deep merging retains keys from an underlying driver when you switch drivers, so `extra="forbid"` rejects switching on top of defaults through local YAML or env. For another database, supply complete configuration without conflicting default keys. The production image omits the defaults file and needs explicit configuration. Declare required fields without defaults and use `= None` for optional fields as needed. Keep real secrets out of Git.

**Test source precedence.** Use real sources: `tmp_path` and `monkeypatch.chdir` for files; `monkeypatch.setenv` and `delenv` for env. Give one field distinct values and remove each winner to verify the next. For a partial YAML override, check both the changed field and an inherited sibling. Load from two working directories in one process to verify paths. Test production configuration with a complete `configuration.yaml` and no defaults file. See [loader tests](../reference/src/orders/modules/settings/loader.test.py).

## Models and enable flags

Split models by section (`api.py`, `database.py`, `nats.py`); see [member order](architecture.md#python-member-order). Keep shared models in `base.py` and root `Settings` and source wiring in `settings.py`. Every non-root model inherits `BaseSettingsModel(BaseModel)` with `extra="forbid"`, directly for sections without an enable flag and through `Integration[Enable]` otherwise. Keep acronyms uppercase in CamelCase: `APISettings`, `NATSSettings`, `SQLiteDatabaseSettings`. Name the enabled model `<Name>Settings`; give the union a separate name such as `NATSSection` if needed.

Use one disabled branch, `Disabled(Integration[Literal[False]])`, and parameterize the enabled model, e.g. `class NATSSettings[Enable: bool = Literal[True]](Integration[Enable])`. Keep `enable` required. Env and dotenv leave string flags untouched, but `Discriminator("enable")` requires a real `bool`. In `EnvSettingsSource` and `DotEnvSettingsSource` subclasses, convert only `enable` leaves with `TypeAdapter(bool).validate_python`, as in the [reference loader](../reference/src/orders/modules/settings/settings.py). Use `Discriminator("enable")` without string tags or field redeclarations; `enable: Enable` and the generic `Literal` suffice. Preserve invalid source values so they fail when they win but do not block valid higher-priority values. Test both outcomes, e.g. dotenv `enable=maybe` with and without env `enable=off`.

**Narrow on `enable`.** Check `if not section.enable` for disabled and `if section.enable` for enabled in entrypoints, app factories, dependencies, and probes. After an early `raise` or `return` from the disabled branch, `ty` narrows the `Literal[False]` / `Literal[True]` union. Read enabled fields (`settings.nats.url`) or pass database settings to a function expecting enabled drivers. If narrowing fails, check the section still uses literals rather than `bool`; no `Disabled` import, `TypeGuard`, `cast`, or suppression is needed. Use `enable` in Python, YAML, and the discriminator; env uses `<PREFIX>__<SECTION>__ENABLE`.

Convert flags at the source, without normalizing whole models or stripping fields before validation. Within the enabled database branch, keep the `type` discriminator and a default `Literal` for each driver. Test disabling via one flag, both driver branches, and rejection of incompatible fields.

Declare log levels with `Literal` (`debug`, `info`, `warning`, `error`, `critical`). Keep `log_level` and `readiness_timeout` as root fields of `Settings`, not in their own sections: every long-running role reads them and a separate `log:`/`health:` block adds a section that no integration owns. Give each process that listens on HTTP its own host/port section (`api` for `serve`, `consumer` for `consume`, `outbox` for the outbox) with distinct default ports, so the roles run side by side on one host without env overrides. Use `datetime.timedelta` for durations and omit units in field names, e.g. `readiness_timeout`. Use ISO 8601 in YAML (`PT2S`) and convert via `total_seconds()` only at APIs expecting a number.
