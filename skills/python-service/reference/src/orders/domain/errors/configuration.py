from http import HTTPStatus
from typing import Literal

from fastapi_typed_errors import BaseError


class ConfigurationErrorCode:
    DATABASE_DISABLED = "DATABASE_DISABLED"


class DatabaseDisabledError(BaseError[Literal["DATABASE_DISABLED"]]):
    http_status = HTTPStatus.SERVICE_UNAVAILABLE
    description = "An integration this process needs is disabled in the configuration"
