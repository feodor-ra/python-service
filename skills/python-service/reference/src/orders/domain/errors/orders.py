from enum import StrEnum
from http import HTTPStatus
from typing import Literal

from fastapi_typed_errors import BaseError

from .base import RejectedError, RetryError


class OrderErrorCode(StrEnum):
    NOT_FOUND = "ORDER_NOT_FOUND"
    USER_SUSPENDED = "USER_SUSPENDED"
    USER_UNAVAILABLE = "USER_SERVICE_UNAVAILABLE"


class OrderNotFoundError(BaseError[Literal[OrderErrorCode.NOT_FOUND]]):
    http_status = HTTPStatus.NOT_FOUND


class UserSuspendedError(RejectedError[Literal[OrderErrorCode.USER_SUSPENDED]]):
    """Terminal for a consumer; 422 for HTTP."""


class UserServiceUnavailableError(RetryError[Literal[OrderErrorCode.USER_UNAVAILABLE]]):
    """Transient for a consumer; 503 for HTTP."""
