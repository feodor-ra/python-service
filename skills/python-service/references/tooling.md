# Tooling, tests, and delivery

## Bootstrap

Copy [pyproject.toml](../assets/pyproject.toml), [Justfile](../assets/Justfile), the [pre-commit config](../assets/pre-commit-config.yaml) as `.pre-commit-config.yaml`, and [CI](../assets/ci.yaml) as `.github/workflows/ci.yaml`. Replace the example package and CLI name `orders` in `[project]`, `[project.scripts]`, coverage, Import Linter, Docker, and CI. Keep only used runtime dependencies. Create `factories/__init__.py` even before the first factory: the development image copies that directory.

Set explicit ranges for runtime, dev, test, and build-backend dependencies: `>=` the oldest supported version and `<` the first unsupported version, e.g. `aiosqlite>=0.22.1,<0.23.0`. Set `requires-python` to `>=3.14.0,<3.15.0`. Start a new service from the verified matrix below, which the runnable reference locks and this standard's tests run against; copy the ranges from [pyproject.toml](../assets/pyproject.toml) rather than resolving them yourself. Resolving a fresh matrix is a separate task: pick candidates with Context7, update `uv.lock`, and rerun `just lint test build` plus the wheel and container checks before accepting them. APIs moved between these lines (FastAPI lifespan dependencies, FastStream ACK internals, `ty` hook entry points), so a different choice costs time on library behaviour instead of the service. Run `uv lock` and track `uv.lock`. Use `uv sync --locked` in CI and clean checkouts; a missing or stale lockfile is an error. For planned upgrades, select the latest compatible stable versions, update the lockfile, and rerun checks. Match local Python and `uv` versions in CI and Docker.

Use official Ruff and `ty` pre-commit repositories at the `rev` versions in `uv.lock`. Ruff hooks check without editing; the `ty` hook checks the entire locked project even on file deletion. Hooks start at the repository root, where Ruff and `ty` look for the project. For a nested service like the [reference](../reference/), keep active hooks at the repository root and use `cd <service directory> && …` in each `entry` so they see the same `pyproject.toml` and `.venv` as `just lint`. Ruff's `--config <path>` alone still resolves relative config paths from the current directory.

Set exactly `all = "error"` in `[tool.ty.rules]`, with no per-rule reductions. Warnings fail `ty check` but do not surface as errors in the editor and hook; enforce `non-exhaustive-match`, `invalid-argument-type`, and `missing-override-decorator` as errors everywhere. Include `src`, `conftest.py`, and `factories` in `[tool.ty.src]`; exclude only migrations. Type-check tests as well as application code; see [fixture annotations](#colocated-tests).

The `ty` hook runs `uv check`, not `ty check`, and uses uv dependency metadata to enable `missing-direct-dependency`. uv does not recognize tests under `src/` as non-package files, so the hook would require `pytest` as a runtime dependency. Limit both exceptions to `[[tool.ty.overrides]]` with `include = ["**/*.test.py", "conftest.py"]`: `missing-direct-dependency = "ignore"` for the hook, and `import-not-found = "ignore"` for [relative test imports](#colocated-tests). All other checks still apply, and the hook rejects `import pytest` in application code. Keep test dependencies out of `[project.dependencies]` and the wheel.

### Fixing ty errors

Fix the boundary that caused the diagnostic:

- **Missing `@override`** (`missing-override-decorator`): put `@typing.override` below `@classmethod`/`@property` and above `def`. Remove redundant `# ruff: ignore[unused-class-method-parameter]` comments; `unused-suppression-comment` flags them.
- **Fake with a different signature** (`invalid-assignment`, `invalid-argument-type` on a library attribute): match names and types exactly rather than using `_timeout` with `**kwargs`. If the stub inherits a `timeout` parameter, suppress `async-function-with-timeout` on that line with an explanation.
- **Attribute absent from a base type** (`missing-attribute` for `handler.subject` in `broker.subscribers`): the collection uses `SubscriberUsecase`; `subject` belongs to `LogicSubscriber`. Narrow with `assert isinstance(handler, LogicSubscriber)` using the public class from `faststream.nats.subscriber`.
- **Untyped library result** (`unsound-return`, `invalid-argument-type: found object`): give fakes the boundary type, e.g. `self.brokers: list[NatsBroker] = [NatsBroker()]` (no broker startup). Narrow values from untyped factories before returning, e.g. `assert isinstance(app, AsgiFastStream)`.
- **Bare generic** (`missing-type-argument`): use `dict[str, Any]` or `list[dict[str, Any]]` rather than a bare `dict` or `list`.
- **Intentionally wrong type** (runtime guard tests such as `get_url({"type": "mysql"})` or `SQLiteDatabaseSettings(..., host=...)`): suppress the exact rule on that line (`# ty: ignore[invalid-argument-type]`, `# ty: ignore[unknown-argument]`). In `type: ignore`, unprefixed codes are mypy codes; use `# type: ignore[arg-type, ty:invalid-argument-type]` only for both tools. Remove obsolete suppressions flagged by `unused-ignore-comment` or `unused-type-ignore-comment`. A relative test import hides the invalid argument from `ty`, so only a mypy `# type: ignore[arg-type]` may be needed there.

```bash
uv python install 3.14
uv lock
just sync
uv run --locked pre-commit install
just lint test build
```

| Area | Verified range | Verified on |
|---|---|---|
| Web framework | `fastapi[standard]>=0.169.0,<0.170.0` | FastAPI 0.169.0 |
| Messaging | `faststream[nats]>=0.7.9,<0.8.0` | FastStream 0.7.9 |
| ORM and drivers | `sqlalchemy[asyncio]>=2.1.10,<2.2.0`, `asyncpg>=0.32.0,<0.33.0`, `aiosqlite>=0.22.1,<0.23.0` | SQLAlchemy 2.1 |
| Settings | `pydantic>=2.14.4,<2.15.0`, `pydantic-settings>=2.16.4,<2.17.0`, `pyyaml>=6.0,<7.0.0` | pydantic 2.14 |
| Typed HTTP errors | `fastapi-typed-errors>=1.0.1,<1.1.0` | 1.0.1 |
| Migrations | `alembic>=1.18,<2.0.0` | Alembic 1.18 |
| CLI and server | `typer>=0.30.1,<0.31.0`, `uvicorn>=0.58.0,<0.59.0` | Typer 0.30 |
| Tooling | `ruff>=0.17.8,<0.18.0`, `ty>=1.5.0,<1.6.0`, `import-linter>=2.18,<3.0.0`, `pre-commit>=4.7.0,<4.8.0` | ruff 0.17, ty 1.5 |
| Tests | `pytest>=9.2.0,<9.3.0`, `pytest-asyncio>=1.5.0,<1.6.0`, `pytest-cov>=7.1.0,<7.2.0`, `pytest-dotted>=0.1.0,<0.2.0`, `pytest-xdist>=3.7,<4.0.0`, `polyfactory>=3.5.1,<3.6.0`, `faker>=40.83.0,<40.84.0` | pytest 9.2 |
| Build | `uv_build>=0.14.0,<0.15.0`, `uv` 0.14.0 | uv 0.14.0 |

Ruff uses `ALL`, `preview`, 120 columns, and double quotes. The template separates global exceptions from test-only exceptions. For one framework signature, use a narrow inline exception with a reason, not a global exemption. `just lint` does not edit files. Import Linter checks direct imports against the [layer matrix](architecture.md). When changing a contract, check that it rejects a forbidden import, not just accepts the current tree. Alembic `env.py` and revisions have separate boundaries.

## Colocated tests

- Place `src/orders/services/orders.test.py` next to `orders.py` and import with `from .orders import create_order`. Add `__init__.py` to its directory and each parent package directory.
- **Relative test imports:** Import package neighbors relatively (`from .application import build_application`, `from . import subscribers`, `from .typer import app`) and other packages absolutely (`from orders.modules.settings import Settings`). `pytest-dotted` gives tests package-qualified names. `ty` cannot map dotted test filenames to packages (astral-sh/ty#839), so the test override ignores `import-not-found`. Relative imports then have type `Unknown`: calls are unchecked and `ty:invalid-argument-type` suppressions are unused. Type stubs to match the replaced boundary and narrow untyped results with `assert isinstance` before returning. The override also hides absolute import typos; `just test` catches them (`ModuleNotFoundError`). Relative imports in application code have no such restriction.
- **Collection:** Use [`pytest-dotted`](https://pypi.org/project/pytest-dotted/) as a test dependency. The template sets `python_files = ["*.test.py"]` in `[tool.pytest.ini_options]` and loads the plugin via `-p pytest_dotted` in `addopts`. The collector loads tests inside their package and does not use pytest assertion rewriting for them. Verify `pytest --collect-only` and `just test` with two xdist workers.
- **Fixture types:** Request fixtures by parameter name without importing `conftest`. Annotate every injected parameter in tests and fixtures (`tmp_path: Path`, `monkeypatch: pytest.MonkeyPatch`, `settings: Settings`). For a yield fixture, use the yielded value's type, not the generator type.
- **No external services:** Use in-memory SQLite with `Base.metadata.create_all`, an async engine, and `StaticPool` when sharing a connection across sessions. Dispose the engine in the fixture. Stub HTTP/gRPC transports or clients, use Fake Redis, and use FastStream `Test…Broker` without network. Limit claims to what the substitute proves.
- **Coverage:** Use `pytest-cov` with `branch = true` and `fail_under = 100` for the full application package. Exclude tests, test support, and migrations, not CLI or handwritten dialect branches. Replace blocking server startup at `run` and verify the Typer command, validation, and launch arguments. Measure the whole package without rounding the threshold.

### Test data factories

- **Data:** Build scenario setup with Polyfactory and Faker from the `test` group: `ModelFactory[Model]` for Pydantic and `SQLAlchemyFactory[Model]` for ORM. Generate irrelevant fields and explicitly supply values the test asserts or uses to link records. Use handwritten input for format or validation tests. Invoke the real use case when verifying that it created an object.
- **Settings:** Set `enable` and `type` explicitly per branch; Polyfactory may not infer a generic's `Literal`. Validate generated `Settings` through a test subclass that returns `(init_settings,)` from `settings_customise_sources` to isolate it from files and env. Use the [real loader](settings-di.md#settings-sources) for source precedence tests.
- **Factory fields:** Override with assignments (`enable = True`, `payload = Require()`) or class methods for computed values. Model `Annotated` can supply generation metadata, but an unassigned annotation in a factory does not override a field: `payload: Annotated[str, Require()]` does not require the argument. Separate `__...__` settings from fields and generators with a blank line.
- **Placement:** Mirror model paths under root `factories/`: `src/orders/modules/database/models.py` → `factories/orders/modules/database/models.py`. Keep factories outside the installed package; only the development image copies them.
- **Fixtures:** A session-scoped fixture returns the factory class (`type[OrderRowFactory]`); request the needed value by fixture name rather than importing the factory. A test-scoped fixture takes the factory class and `faker`, creates a local subclass with `create_factory(__faker__=faker, __random__=faker.random)`, and returns the built object. If values are known only in the test body, return a typed function accepting them and building a fresh object. Leave the session-scoped class unchanged; Faker resets the seed before each test.
- **Async ORM:** To persist a record, open `async with session_factory.begin() as session` in an async fixture, bind `__async_session__=session` to a local subclass, and call `await factory.create_async(...)`. Use `SQLAlchemyPersistenceMethod.FLUSH`: the factory writes and refreshes the object, then the session context commits on success and closes. The row is now visible to another session. Use `expire_on_commit=False` to read loaded fields after close. Use `Ignore()` for ORM/server defaults you want to keep and `__set_primary_key__ = False` when the ORM or database generates the key. Use `Require()` for scenario-specific data, e.g. a serialized outbox event rather than a random string. Verify the saved row in a separate session. See [factories](../reference/factories/orders/modules/database/models.py), [async fixtures](../reference/conftest.py), and [redelivery tests](../reference/src/orders/services/orders.test.py).

## Wheel and container

`uv build` produces an sdist and wheel. In a clean directory outside the checkout, create an environment with `uv venv` and install using `uv pip install --python .venv/bin/python "$wheel"`, with an absolute wheel path. Without `--python`, an active `VIRTUAL_ENV` (including from `uv run`) may redirect installation to the checkout. Run `.venv/bin/<command> --help`, verify Alembic resources, and run required one-shot commands without network access using local [configuration files](settings-di.md#settings-sources). Verify migration creates a nonempty SQLite file; see the [CI smoke test](../assets/ci.yaml).

Keep tests in the repository and sdist; exclude `**/*.test.py` from wheels with `[tool.uv.build-backend] wheel-exclude`. Package resources (`env.py`, `script.py.mako`, revisions) are included automatically; confirm by listing the archive.

Generate the initial Alembic revision using real `env.py` and file-backed SQLite (`alembic revision --autogenerate` with database settings in env). Run `upgrade head` and autogenerate again; expect zero differences against `Base.metadata`. The initial revision imports only `alembic.op` and `sqlalchemy`. A failed database connection in the `migrate` command may exit nonzero with a driver traceback; do not mask it as a readiness status.

Copy [Dockerfile](../assets/Dockerfile), [compose.yaml](../assets/compose.yaml), and [dockerignore](../assets/dockerignore) as `.dockerignore`. All long-running roles share one image and `ENTRYPOINT`; only `command` changes.

Use Alpine (`python:<version>-alpine`). Check the lockfile for compatible `musllinux_<…>_x86_64`/`aarch64` wheels for compiled dependencies; add `build-base` in the builder if needed. Pin base images by digest (`name:tag@sha256:…`) and update tag and digest together via `docker buildx imagetools inspect <image>`. Install `curl` in runtime via `apk add --no-cache curl`; set Compose healthchecks to `curl --fail --silent --output /dev/null <url>`.

Use an allowlist `.dockerignore`: start with `*`, add only required paths with `!`, and remember the last match wins. Allow package directories individually (`!src/orders/dependencies/`, `!src/orders/modules/`, …), not all of `src/`. Re-exclude `**/__pycache__` and `**/*.pyc` at the end. Verify the actual context with `printf 'FROM scratch\nCOPY . /ctx\n' | docker buildx build -f - --output type=tar . | tar -t`.

The Dockerfile has two builders and two final targets sharing `runtime`:

- `builder`: production venv via `uv sync --locked --no-dev --no-install-project`, then `uv sync --locked --no-dev --no-editable`. It includes runtime dependencies and the project from a wheel without test files.
- `builder-dev` (from `builder`): `uv sync --locked`, with `dev` and `test` tools and an editable project pointing to `/app/src`.
- `runtime`: Alpine, `curl`, an unprivileged user, and a shared `ENTRYPOINT`.
- `production`: copy only the production venv and explicitly remove `*.test.py`, `conftest.py`, and `configuration.default.yaml`. These exist in the build context for development; removal guards against `.dockerignore` regressions. Check with `find -name '*.test.py'` and `command -v ruff` in CI.
- `development`: copy the dev venv, `src/`, `factories/`, `conftest.py`, `pyproject.toml`, `uv.lock`, `Justfile`, `pre-commit-config.yaml`, and service defaults (in-memory SQLite, NATS disabled). Include the same digest-pinned `uv` as the builders and install `bash` and `just` via apk for recipes running `uv run`. Make `/app` writable by the user and set it as `HOME` for tool caches. Omit `git` and `.git`; pre-commit is a checkout hook, not a container check. In Compose use `build.target: development`.

Run `just lint test build` in development on image defaults, as on the host. Fix races that only surface in the slower container (see [readiness](providers.md#liveness-and-readiness)) instead of skipping container tests.

The development Compose template starts without mounted files; override values through `environment`. Supply production settings via env, a read-only `configuration.yaml` in `WORKDIR`, or file secrets. For driver changes, check [source precedence](settings-di.md#settings-sources). Give each role its own Compose service; apply the single-replica [outbox deployment rule](persistence.md#outbox). Set URLs, ports, migration profile, and healthchecks for the service; the template shows only HTTP, not a production stack.

Run `docker compose config` and build both images with explicit `--target`: otherwise Docker selects the last stage (`development`). In production verify the absence of `*.test.py`, `conftest.py`, `src/`, `factories/`, defaults, test dependencies, and tools. In development verify they exist and `just lint test build` passes. Check `docker run --rm <image> --help`, `docker run --rm <image> migrate`, and health reaching `healthy`. Keep secrets out of the image. Give the unprivileged container user access to SQLite volumes and directories or `migrate`/`serve` fails with `unable to open database file` and readiness reports `failed: ["database"]`. Run migrations as a separate container invocation, not at server startup. With an unavailable broker, verify that `consume` does not finish startup, liveness responds, readiness returns `503` with `failed: ["lifecycle"]`, and SIGTERM exits gracefully (`shut down gracefully`, exit code 0).
