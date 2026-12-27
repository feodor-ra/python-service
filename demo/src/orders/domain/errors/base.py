"""Consumer-facing outcome categories, declared by inheritance so a provider maps an exception
to an outcome without inspecting it: `RetryError` -> redelivery, `RejectedError` -> terminal.

A category is an intermediate generic class WITHOUT a code of its own, so it never shows up in
OpenAPI as a fake response; the concrete subclass brings the code:

    class UserSuspendedError(RejectedError[Literal["USER_SUSPENDED"]]):
        http_status = HTTPStatus.UNPROCESSABLE_ENTITY

Every concrete error stays a fastapi-typed-errors BaseError: HTTP providers render it through
`with_errors(router, auto=True)`; other providers ignore the HTTP metadata.
"""

from http import HTTPStatus
from typing import TypeVar

from fastapi_typed_errors import BaseError

Code = TypeVar("Code", bound=str)


class RetryError(BaseError[Code]):
    """Redeliver: the failure is transient (a dependency is down, a lock is busy)."""

    http_status = HTTPStatus.SERVICE_UNAVAILABLE
    description = "Temporary failure; the operation may be retried"


class RejectedError(BaseError[Code]):
    """Terminal: a business rule rejected the message; retrying cannot change the outcome."""

    http_status = HTTPStatus.UNPROCESSABLE_ENTITY
    description = "Rejected by a business rule; retrying will not help"
