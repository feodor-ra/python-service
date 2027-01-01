# Layers and import direction

```text
<repo>/
├── AGENTS.md                       # Domain, process roles, and when to use python-service
├── docs/<name>.md                  # Details about one domain or processing flow
├── conftest.py                     # Shared fixtures
├── pyproject.toml / uv.lock / .python-version
├── Justfile / Dockerfile / compose.yaml / .dockerignore
├── .gitignore / .pre-commit-config.yaml / .github/workflows/
├── configuration.default.yaml / configuration.yaml  # Settings sources (see settings-di.md)
└── src/<service>/
    ├── __init__.py
    ├── entrypoints/
    │   ├── typer.py                 # The Typer app; imports every command module at top level
    │   ├── <provider>.py            # Process command: serve, consume, outbox, etc.
    │   └── migrate.py               # One-shot database commands: migrations, data imports
    ├── dependencies/
    │   ├── settings.py              # Shared loader and one lifespan alias
    │   ├── domain.py                # DI aliases shared by multiple providers
    │   └── <provider>/              # DI markers, resource factories, startup and cleanup
    ├── infra/<provider>/
    │   ├── application.py          # Assembly only: include routers, handlers, middleware
    │   ├── routes.py               # build_*_router() -> APIRouter over service functions
    │   └── …                       # Health, frontend, subscriptions, error handlers
    ├── services/
    │   ├── <scenario>.py            # Public use cases, private operations, DTOs
    │   └── <scenario>.test.py       # Tests for the adjacent module
    ├── domain/
    │   ├── <topic>.py               # Pydantic contracts, Annotated, events, Protocol
    │   └── errors/                  # Errors by domain topic
    └── modules/
        ├── settings/               # BaseSettings, sources, section models
        ├── database/               # SQLAlchemy: engine, sessions, models, migrations/
        └── <integration>/          # Client type, factory, and technical operations
```

Name `<provider>` after the technology (`fastapi`, `faststream`) by default; use role names for multiple providers of the same technology. Match names across `entrypoints`, `dependencies`, and `infra`. Outbox has its own role and name. Create directories only when used. Keep `__init__.py` empty or use explicit re-exports. The layout has no `entities/`, top-level `errors/`, `services/handlers/`, or root `tests/`.

| From | Allowed direct imports from other internal layers |
|---|---|
| `entrypoints` | `dependencies`, `infra`, `services`, `domain`, `modules` |
| `infra` | `dependencies`, `services`, `domain`, `modules` |
| `services` | `dependencies`, `domain`, `modules` |
| `dependencies` | `domain`, `modules` |
| `modules` | `domain` |
| `domain` | None |

Use Import Linter for direct imports; the matrix allows transitive access through valid edges. Write one `forbidden` contract per matrix row with `allow_indirect_imports = true` (copy the six from [pyproject.toml](../assets/pyproject.toml)); the `layers` contract type also forbids valid indirect edges such as `entrypoints` reaching `domain`, so a passing `layers` build is stricter than the standard and a failing one sends the agent to rewrite legal code. When changing a contract, check that it rejects a forbidden import, not only that it accepts the current tree. See [persistence](persistence.md) for the additional Alembic revision rule. `domain` can use external contract libraries such as Pydantic and `fastapi-typed-errors`.

## Where code belongs

- **`entrypoints`** loads settings, checks required integrations before opening resources, assembles the app, and starts Uvicorn, a consumer, outbox, or a one-shot command. A command module is a plain function (`serve`, `consume`, `migrate`) that imports nothing from `typer.py`. `typer.py` owns `app = Typer(name="<service>", no_args_is_help=True, pretty_exceptions_enable=False)`, imports the command modules at its top level, and registers them by an explicit list in `register_commands()`; the console script `main()` calls that and `app()`. With this direction there is no cycle, so a lazy import inside `main()` and a `@app.command()` decorator in a command module are both the wrong shape; see [typer.py](../reference/src/orders/entrypoints/typer.py). Keep `pretty_exceptions_enable=False` so a configuration error exits with its message rather than a rich traceback. Use explicit registration rather than filesystem discovery. One-shot commands over the database (Alembic `migrate`, imports from a previous storage) live together in `migrate.py`, each as a function that loads settings, checks the database is enabled, and runs one service function.
- **`dependencies`** binds settings to database, Redis, broker, and other resource lifecycles. Functions are directly callable; DI metadata lives here, not in integration clients. This layer does not run use cases.
- **`infra`** builds a provider from loaded settings. Use one factory for production and tests. `application.py` only assembles: it creates the app, passes resource dependencies with `Depends(..., scope="lifespan")`, calls `include_router` on routers built elsewhere, and registers exception handlers and middleware; routes and static mounting live in sibling modules that each expose `build_<name>_router(...) -> APIRouter`. A service function is registered directly with `add_api_route`; see [routes and endpoint adapters](providers.md#fastapi). Handle failures here when they never reach the use case, such as malformed messages.
- **`services`** uses module functions, not service classes. Public functions take simple values, domain Pydantic models, and explicitly typed resources, including aliases from `dependencies`. Return public models, simple values, or an internal [DTO](#python-member-order) such as a report for a CLI command. Other layers call public functions; transactional use cases pass the active session explicitly to nested operations. Reuse via direct calls rather than a DI container in business code. Functions that turn an external input into a domain object live here too, beside the scenario that calls them: parsing a QR string, validating a JSON body into its model, converting an integration's wire model into a domain model. They are plain module functions without a session.
- **`domain`** defines inputs, outputs, events, protocols, and errors, and the pure rules over them that never touch the outside world: money arithmetic, state transitions, name normalization. See [public models](providers.md#public-payload-models). Reading an external format (a string, a JSON body, a vendor's response) is not a domain rule; put it in `services`. Keep DI bindings out of this layer. Keep `Annotated` for a public schema next to its type; when providers' transport metadata conflicts, use the explicit entrypoint described in [DI](settings-di.md).
- **`modules`** owns external operations and connections, not business decisions. Use `httpx2.AsyncClient` and a separate `NewType` for each HTTP integration. Each integration exports an `async` context manager `open_<client>(settings) -> AsyncGenerator[Client]` that applies the URL, timeouts, and headers from its settings; `dependencies` checks `enable`, narrows, and calls it. Client functions take that type and return the integration's wire models. Retry only transient transport failures, with a finite budget (`tenacity` or an equivalent), and translate transport errors into concrete domain errors at the client boundary. Wire models live beside the client. Keep ORM models here and public API models in `domain`. Use the ORM directly rather than adding generic repositories that only wrap it.

## AGENTS.md and docs

Keep the service's `AGENTS.md` current with the code. At the end of each task, capture what the next agent needs to know that it could not infer from the previous revision. Keep it short; leave facts readily available in code, `pyproject.toml`, or `--help` there.

- **`AGENTS.md`:** Always-needed context: purpose, process roles and required integrations, domain terms and boundaries, layer ownership, invariants, and pointers to detailed docs. Write domain workflows as steps with completion criteria (e.g., update the transition rules when adding an order status).
- **`docs/<name>.md`:** One topic per file: data schemas, state machines, algorithms, rationale, integration contracts, and edge cases. Name files by topic (`order-lifecycle.md`, `outbox-delivery.md`). In `AGENTS.md`, describe what each file covers and when to open it.

## Python member order

In modules and classes: public constants, private constants, public classes, public functions, private classes, private functions. Annotated class fields are part of the declaration, not constants; leave ORM columns, `model_config`, and Pydantic fields in place. Put `__all__` immediately after imports. Keep aliases that refer to a local definition (`SettingsDependency`, `AckDepends`, `DatabaseSettings`) beside that definition rather than in the constants block. Define names before they are used at runtime.

Use functions, explicit arguments, and modern types in new application code: PEP 695 (`class Model[T]`, `def f[T](...)`, `type Alias = ...`), `Protocol`, `NewType`, and narrowing by concrete class or discriminator. Use `TypedDict` for internal DTOs that stay inside the process: a projection built from typed ORM values, a value exchanged between `services` and `modules`, a report returned to a CLI command. `ty` checks the fixed keys and types without runtime validation. Use `dataclass` only when a library contract requires a class; never as a DTO. Use [public models](providers.md#public-payload-models) across process boundaries, including health. Use classes for data structures and library contracts, not hidden orchestration through inheritance or dunder methods. Mark overrides (including `settings_customise_sources` and settings-source `__call__`) with `typing.override`; see [ty fixes](tooling.md#fixing-ty-errors). Verify runtime aliases at route and subscription registration. If the provider cannot unwrap `type Alias = Annotated[...]`, use `Alias = Annotated[...]` at that boundary. A `type` alias is not a class for `isinstance()` or `case Alias()`.

Inside a function body, separate meaning blocks with one blank line: setup, the main call, result assembly, each `try`/`except` arm. A reader should see the steps of the function before reading a line of it.
