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

In FastAPI, annotate input and return with the model. To set a status via a `Response` parameter, mutate the status and return the model so validation and OpenAPI still use it. If the transport needs bytes, as with FastStream `AsgiResponse`, instantiate the model, serialize with `model_dump_json().encode()`, and pass status and `Content-Type` separately. The model defines the response shape, not an adapter dictionary.

When migrating an existing response to a model, preserve public names, statuses, and field presence rules. If successful readiness used to omit `failed`, keep omitting it rather than sending `null`; the [reference health model](../reference/src/orders/domain/health.py) uses `Field(default=None, exclude_if=lambda value: value is None)`. Test actual JSON for success and failure and check the public shape in OpenAPI where available. See [base models](../reference/src/orders/domain/models.py), [FastAPI](../reference/src/orders/infra/fastapi/health.py), and [FastStream](../reference/src/orders/infra/faststream/health.py).

## FastAPI

- `entrypoints/<provider>.py` runs Uvicorn. `infra/<provider>/application.py` returns the root `FastAPI` app. Route and middleware factories receive configuration rather than reading env or opening connections.
- Get `info.version` from installed distribution metadata: `from importlib.metadata import version`, then `FastAPI(title="orders", version=version("orders"), ...)`. Use `[project].name` rather than the import name if they differ. Regular and editable installs both supply metadata; do not read `pyproject.toml` at runtime or fall back to a version string if the package is missing. App version does not govern `/v1` or `/v2`.
- Typically register the public function from `services` directly with `add_api_route`. Its parameters and models define the OpenAPI contract. Use `POST`, `PUT`, `PATCH`, or `DELETE` for writes and side effects as appropriate. `GET` leaves state unchanged.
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
- Invalid payloads never reach the service. Send them to a configured DLQ or discard them. Set up and test a decode/validation error path on the actual transport before invoking application code; manual ACK does not imply automatic rejection of invalid JSON. Route only the intended failures there.
- Run a consumer and its health endpoints in one process, e.g. `AsgiFastStream` with ASGI health routes on one server. Test routing on the assembled app. Share one application context between subscriptions and health; an HTTP sub-app does not inherit it automatically. Avoid a second FastAPI lifespan for the same resources.
- Set readiness in the resource lifespan immediately after publishing resources, and clear it in `finally`. `after_startup` races with the first readiness request: FastStream calls `task_status.started()` before broker startup and reports ASGI startup before `after_startup`. Slow environments such as containers can reveal intermittent `failed: ["lifecycle"]`.
- On shutdown, mark unready first (`on_shutdown`, before broker drain) and stop accepting deliveries. Keep resources available during a bounded drain, then stop waiting or cancel remaining work according to provider API. Leave unfinished deliveries unacknowledged, then close connections. Verify timeout behavior and unacknowledged deliveries; stopping the wait does not prove cancellation.

Test the use case directly and subscription wiring with an in-memory `Test…Broker` around the configured broker. It may not run app lifespan; open test resources or inject them into context and spy at the message operation boundary. Test validation, ACK, retry and reject, and unexpected failures separately. In-memory tests do not prove transport guarantees.

## Liveness and readiness

Expose `/health/live` and `/health/ready` for long-running processes (`serve`, `consume`, `outbox`, background providers). One-shot commands return an exit code without listening on HTTP. Liveness does not check integrations. Readiness checks startup and shutdown state and probes enabled, used databases, brokers, and Redis without mutating state (e.g. `SELECT 1` or ping with result validation). Lack of traffic is not a failed subscription. Errors, unconfirmed pings, and an expired configurable overall deadline return `503`. Run independent probes concurrently and fit client timeouts into the overall budget. Return safe component names, not exceptions. A missing resource for an enabled component makes the process unready. Readiness reports status without pausing subscriptions. Do not probe external HTTP integrations; translate actual HTTP-call unavailability into a typed `503`.

With `AsgiFastStream`, pass exact `/health/live` and `/health/ready` paths in `asgi_routes`, not mount prefixes. Use `faststream.asgi.get` and pass one explicit `ContextRepo`. ASGI lifespan does not receive the app automatically; bind context and broker at assembly and test real startup and shutdown. Use `Context(key, default=None)` to let a probe convert a missing resource to `503`; without `default`, lookup raises before the handler runs.
