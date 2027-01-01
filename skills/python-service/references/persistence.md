# Persistence, transactions, and transactional outbox

## Database and Alembic

Use SQLAlchemy async ORM. `modules/database/` defines ORM models, the engine, and the `async_sessionmaker[AsyncSession]` factory. The lifespan owns and disposes the engine. Use one session per concurrent use case. Select the pool in `get_pool_class(settings: DatabaseEnabled) -> type[Pool] | None`, not inline: SQLite `:memory:` uses `StaticPool`; other databases use their dialect default (`None`). Reuse `is_in_memory(settings)` wherever the distinction matters.

Declare columns inside `Annotated` without assignment: `event_type: Mapped[Annotated[str, mapped_column(String(64))]]`. Reuse column configurations via aliases, e.g. `PrimaryKey = Annotated[UUID, mapped_column(primary_key=True, default=uuid4)]` and `Mapped[PrimaryKey]`. Put generators (`default`, `server_default`) in `mapped_column`, not in attribute assignments. `expire_on_commit=False` lets you build DTOs after commit but does not make lazy loads safe outside a session. Return public models, not ORM objects.

Discriminate database settings first by `enable`, then by driver `type`. Prefer portable ORM code and use in-memory SQLite for the same application path. Isolate database-specific guarantees in `modules/database` and call them after narrowing with `match`, `TypeIs`, or a concrete model guard. Any function that depends on the driver takes the enabled union and ends in one `match` over its members (`case SQLiteDatabaseSettings():`, `case PostgresDatabaseSettings():`) with no `case _`: `ty` reports `non-exhaustive-match` when a driver is added, so the next driver cannot be added silently; see [`get_url`](../reference/src/orders/modules/database/connection.py). A `type` alias over the union is not a class, so match the concrete classes. If a function needs a terminal branch after an exhaustive match, end with an explicit `raise`. For field-value filters such as `path == ":memory:"`, use `isinstance` and comparison rather than a guarded case. Unit tests can stub the dialect boundary and check selection, errors, and arguments; they do not prove real database lock behavior.

Run Alembic as a one-shot Typer command. Package `env.py`, revisions, the template, and other migration resources for wheel installs. `env.py` can import current metadata for autogenerate. Historical revisions stand alone: forbid imports from current ORM models, `services`, `infra`, `dependencies`, and `entrypoints` in revisions, not throughout the Alembic environment. Server startup does not run migrations. On SQLite `:memory:` only, [`open_session_factory`](../reference/src/orders/modules/database/connection.py) creates a fresh schema with `Base.metadata.create_all` when opening the engine. That database is new on every start and disappears at shutdown, so a separate migration cannot prepare it. File-backed SQLite and PostgreSQL still require `migrate`. Test that tables exist in memory but not in a fresh file. Use in-memory SQLite for local development, CI, and development image defaults; a migration there leaves no data behind. Exclude the entire migrations directory from coverage; standard SQLite tests use `Base.metadata`, not migration history.

## Transaction boundary

The public use case decides when to begin, commit, and roll back, and how to handle failure. A nested operation in an atomic use case joins the **same transaction** via the active session or explicit access to it and does not commit independently. A standalone public operation may open its own transaction. Keep transaction ownership out of DI, transport handlers, and ORM adapters. Justify any long network I/O inside a transaction. Plan the order of nontransactional effects, partial success, and rollback consequences.

```python
async def place_order(command: PlaceOrder, sessions: SessionFactory) -> OrderPlaced:
    async with sessions.begin() as session:
        order = await _write_order(session, command)
        outcome = _build_order_placed(order)
        session.add(OutboxRow(id=outcome.event_id, payload=outcome.model_dump_json()))
    return outcome
```

## Redelivery

Make the use case idempotent, not merely able to return without error on a second call. Use a business key or durable event ID to prevent duplicate effects under concurrent delivery. If you need a processing record, enforce uniqueness and persist it **in the same transaction** as the result. A `SELECT` before writing does not prevent races: two concurrent deliveries both read `created` and both write. Make the transition one conditional statement, `UPDATE … WHERE id = ? AND status = 'created' RETURNING id`; a second delivery updates zero rows, which is the already-processed signal, and a missing row is a separate lookup after it. Test it by running two deliveries of the same event with `asyncio.gather` and asserting both acknowledge while the transition happens once; see [the reference transition](../reference/src/orders/services/orders.py) and [the concurrent test](../reference/src/orders/services/orders.test.py). ACK an already processed delivery after verifying the saved result; never ACK a rollback as success. If the ACK is lost after commit, redelivery must not repeat the effect. Irreversible external effects need their own idempotency key or equivalent guarantee beyond the SQL transaction.

## Outbox

- When event loss is unacceptable, write the business result and **all required events** atomically. Validate at write time and persist the serialized payload, stable ID, and destination or contract version. Serialize with the public alias format (`model_dump_json(by_alias=True)`, see [public payload models](providers.md#public-payload-models)); the publisher and every consumer read that format. For lossy notifications, direct publication after commit is enough.
- Deploy a separate `outbox` provider from the same package and image, with its own Typer command and health. Run exactly one replica with no overlap during rollout (e.g., Deployment with `Recreate`; no Compose scaling). Enforce this at deployment, without application leases, distributed locks, or replica guards.
- Publish outside the database transaction. Mark `published` only after the broker confirms publication. A crash between publication and marking can duplicate a delivery; reuse the ID across attempts. This is not exactly-once. Publish the stored payload without revalidating it against the current schema. Mark a corrupt record `failed`.
- Retry with a delay and a finite limit. At exhaustion, persist `failed`, alert, and keep processing other records. Manual retries after repair keep the same ID. Define ordering, cleanup, and operator commands per service. Skipping failed records precludes a global ordering guarantee.
- Keep broker publication, client types, and wire models in `modules/<broker>/`, domain events in `domain/`, and publication decisions in `services/`. Test atomic writes, publish failure and retry, stable payload and ID, `pending → published/failed`, and continued processing after failure.
