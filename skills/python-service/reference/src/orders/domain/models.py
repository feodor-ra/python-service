"""Base models for the service's public input and output payloads."""

from pydantic import BaseModel, ConfigDict
from pydantic.alias_generators import to_camel


class PayloadModel(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, extra="forbid", strict=True)


class RequestModel(PayloadModel):
    """A payload received from a caller."""


class ResponseModel(PayloadModel):
    """A payload emitted by the service."""
