# HTTP, consumers, and health

## Public payload models

Use concrete Pydantic models for structured inputs and outputs at external boundaries: HTTP bodies, JSON responses, broker events, and operational responses including `/health/live` and `/health/ready`. Name the concrete model in public annotations, even for a single field. DI resources, framework `Request`/`Response`, and scalar path parameters are not body models.

Keep models in `domain`. Input and output base classes share `extra="forbid"` and `strict=True`: reject unknown fields and do not coerce `"1"` into `1`. Model nested objects with fixed keys as well. `additionalProperties: false` tells consumers the schema is closed. For a genuinely open map such as labels, type the map and explain why keys are data rather than contract fields.

```python
from pydantic import BaseModel, ConfigDict
from pydantic.alias_generators import to_camel


class PayloadModel(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, extra="forbid", strict=True)


class RequestModel(PayloadModel):
    """Payload supplied by the caller."""


class ResponseModel(PayloadModel):
    """Payload returned by the service."""
```

Put constraints in `Annotated` and field-specific attributes on the field. `Field(gt=0)`, `max_length`, `SkipJsonSchema`, and a default that is a plain value travel with the type (`timeout: Annotated[timedelta, Field(gt=0)]`, `count: Annotated[int, Field(default=1)]`) and can be reused across models. `alias`, `exclude`, `exclude_if`, `serialization_alias`, and `default_factory` are applied by Pydantic only when `Field` sits on the field itself: inside an `Annotated` alias they are silently ignored, so the wire format drifts without an error. Declare those on the field (`detail: str = Field(alias="error")`, `failed: list[str] | None = Field(default=None, exclude_if=lambda value: value is None)`) and test the serialized keys.

Serialize every payload that leaves the process through the model with `by_alias=True`: `model_dump_json(by_alias=True)` for outbox rows and raw broker bodies, `model_dump(mode="json", by_alias=True)` for clients that take a mapping. `populate_by_name=True` accepts both spellings on input, but a plain `model_dump_json()` emits field names (`order_id`), so a consumer that validates the alias would reject the service's own event. FastAPI's `response_model` already serializes by alias. Assert the exact wire keys in tests (`json.loads(payload)["orderId"]`) rather than only re-validating with the same model, which accepts either spelling. See [outbox serialization](../reference/src/orders/services/orders.py) and the [wire assertion](../reference/src/orders/services/orders.test.py).

In FastAPI, annotate input and return with the model. To set a status via a `Response` parameter, mutate the status and return the model so validation and OpenAPI still use it. If the transport needs bytes, as with FastStream `AsgiResponse`, instantiate the model, serialize with `model_dump_json().encode()`, and pass status and `Content-Type` separately. The model defines the response shape, not an adapter dictionary.

When migrating an existing response to a model, preserve public names, statuses, and field presence rules. If successful readiness used to omit `failed`, keep omitting it rather than sending `null`; the [reference health model](../reference/src/orders/domain/health.py) uses `Field(default=None, exclude_if=lambda value: value is None)`. Test actual JSON for success and failure and check the public shape in OpenAPI where available. See [base models](../reference/src/orders/domain/models.py), [FastAPI](../reference/src/orders/infra/fastapi/health.py), and [FastStream](../reference/src/orders/infra/faststream/health.py).

## FastAPI

- `entrypoints/<provider>.py` runs Uvicorn. `infra/<provider>/application.py` returns the root `FastAPI` app. Route and middleware factories receive configuration rather than reading env or opening connections.
- Get `info.version` from installed distribution metadata: `from importlib.metadata import version`, then `FastAPI(title="orders", version=version("orders"), ...)`. Use `[project].name` rather than the import name if they differ. Regular and editable installs both supply metadata; do not read `pyproject.toml` at runtime or fall back to a version string if the package is missing. App version does not govern `/v1` or `/v2`.
- A sibling `routes.py` exposes `build_<name>_router(...) -> APIRouter`; `application.py` includes it. Register the public function from `services` directly with `add_api_route` and pass transport-only metadata there (`operation_id`, `summary`, `status_code`). The function's parameters and models define the OpenAPI contract: a body model, return model, `SessionFactory`-style aliases, and scalar path parameters by name. Use `POST`, `PUT`, `PATCH`, or `DELETE` for writes and side effects as appropriate. `GET` leaves state unchanged.
- Transport metadata that cannot go into `add_api_route` is an annotation on the parameter. A public path name that differs from the Python name (`id`, `rowId`) becomes a shared alias in `dependencies/domain.py` (`SplitId = Annotated[str, Path(alias="id")]`), and the service function declares `split_id: SplitId`, so the same function registers unchanged. A status chosen at runtime comes from a `Response` parameter. Write a wrapper function in `routes.py` only when the service function's signature cannot be the endpoint at all, and then keep it a one-line delegation with a converted argument; business decisions, including turning `None` into a not-found error, stay in `services`.
- Define application errors in `domain/errors/` with `fastapi-typed-errors`, stable codes, and HTTP statuses. Register `app.add_exception_handler(BaseError, handle_base_error)`. Call `with_errors(router, auto=True)` on creation before the first route. Use inference rather than duplicate `Raises[...]` declarations or `check_raises`, which checks explicit declarations. Test actual status, `{code, detail}`, and the matching OpenAPI response. Translate third-party exceptions when the contract calls for it; keep unexpected failures distinct from expected business rejections. Never return raw exceptions or secrets. Other providers use the same error types without HTTP metadata.
- Version with `app.include_router(..., prefix="/v1")` and successive prefixes, not `fastapi-easy-versioning` or mounted sub-apps. Add a version only for breaking changes such as removing fields or routes or changing types. Register shared routes once and include them in both versions; register replacements separately and omit removed routes from the new version. Each method and path has one implementation. Test behavior and OpenAPI for every affected version.

```python
# In the root app factory. Version-specific routers contain only differences.
app.include_router(common_routes(settings), prefix="/v1")
app.include_router(order_routes_v1(settings), prefix="/v1")
app.include_router(common_routes(settings), prefix="/v2")
app.include_router(order_routes_v2(settings), prefix="/v2")
```

## FastStream

- Pick a broker and mode for the required guarantees. Core NATS does not provide durable queuing with ACK and redelivery; JetStream, RabbitMQ, and others differ. Verify ACK, NACK, reject, retry, attempt limits, and publish confirmation for the selected mode. Treat guarantees as broker-specific.
- `infra/<provider>/` registers subscriptions and message schemas. `dependencies/<provider>/` binds the current message's operations to narrow domain types such as `Callable[[], Awaitable[None]]`; distinguish operations by type as needed. Keep `NatsMessage` and other framework message objects out of services.
- Use manual ACK where supported, e.g. `ack_policy=AckPolicy.MANUAL`. The service chooses ACK, retry, or reject; the adapter implements it. Returning is not an ACK. ACK after commit. An unhandled exception or lost ACK leaves delivery subject to broker redelivery policy. Use concrete coded domain errors to distinguish expected retries and terminal failures. Define what happens at exhaustion and whether to notify per service.
- Invalid payloads never reach the service. Send them to a configured DLQ or discard them, and make the decision in the handler the broker calls on a decode failure, not only in the decoder: with FastStream, a decoder that raises `ValidationError` without a subscriber-level error handler leaves the message unacknowledged and logs a traceback per delivery, which is neither DLQ nor discard. Register the subscriber with an `error_strategy` (or wrap the decoder so an invalid body is acknowledged, logged once, and returns without calling the use case), and test on the real assembled app that an invalid body is acknowledged, changes no state, and produces one log record without a traceback. Manual ACK does not imply automatic rejection of invalid JSON. Route only the intended failures there.
- Run a consumer and its health endpoints in one process, e.g. `AsgiFastStream` with ASGI health routes on one server. Test routing on the assembled app. Share one application context between subscriptions and health; an HTTP sub-app does not inherit it automatically. Avoid a second FastAPI lifespan for the same resources.
- Set readiness in the resource lifespan immediately after publishing resources, and clear it in `finally`. `after_startup` races with the first readiness request: FastStream calls `task_status.started()` before broker startup and reports ASGI startup before `after_startup`. Slow environments such as containers can reveal intermittent `failed: ["lifecycle"]`.
- Startup must not depend on the broker being reachable. `NatsBroker` reconnects without a retry limit by default, so with an unreachable URL the process keeps retrying in the background, the health server still answers, and readiness alone reports the outage. Keep that default for long-running roles: a bounded reconnect budget makes the broker give up and the process exit nonzero, which turns a broker outage into a crash loop. Verify with the broker unreachable: `live 200`, `ready 503` with the broker's name in `failed`, and a SIGTERM that logs `shut down gracefully` and exits; see the [container check](tooling.md#wheel-and-container). Liveness must never wait on a connection.
- On shutdown, mark unready first (`on_shutdown`, before broker drain) and stop accepting deliveries. Keep resources available during a bounded drain, then stop waiting or cancel remaining work according to provider API. Leave unfinished deliveries unacknowledged, then close connections. Verify timeout behavior and unacknowledged deliveries; stopping the wait does not prove cancellation.

Test the use case directly and subscription wiring with an in-memory `Test…Broker` around the configured broker. It may not run app lifespan; open test resources or inject them into context and spy at the message operation boundary. Test validation, ACK, retry and reject, and unexpected failures separately. In-memory tests do not prove transport guarantees.

## Liveness and readiness

Expose `/health/live` and `/health/ready` for long-running processes (`serve`, `consume`, `outbox`, background providers). One-shot commands return an exit code without listening on HTTP. Liveness does not check integrations. Readiness checks startup and shutdown state and probes enabled, used databases, brokers, and Redis without mutating state (e.g. `SELECT 1` or ping with result validation). Lack of traffic is not a failed subscription. Errors, unconfirmed pings, and an expired configurable overall deadline return `503`. Run independent probes concurrently and fit client timeouts into the overall budget. Return safe component names, not exceptions. A missing resource for an enabled component makes the process unready. Readiness reports status without pausing subscriptions. Do not probe external HTTP integrations; translate actual HTTP-call unavailability into a typed `503`.

The readiness body is `{"status": "ok", "checks": [sorted probe names]}` or, on failure, `{"status": "unavailable", "checks": [...], "failed": [sorted failed names]}` with `503`; `failed` is omitted on success, not sent as `null`. Reuse the reference [`run_probes`](../reference/src/orders/domain/health.py): one overall deadline for all probes, probes started concurrently, safe component names, no exception text. A missing resource for an enabled component is the component's name in `failed`; the startup or shutdown window is `failed: ["lifecycle"]`. Assert the exact JSON of both outcomes in tests, not only the status code.

With `AsgiFastStream`, pass exact `/health/live` and `/health/ready` paths in `asgi_routes`, not mount prefixes. Use `faststream.asgi.get` and pass one explicit `ContextRepo`. ASGI lifespan does not receive the app automatically; bind context and broker at assembly and test real startup and shutdown. Use `Context(key, default=None)` to let a probe convert a missing resource to `503`; without `default`, lookup raises before the handler runs.
