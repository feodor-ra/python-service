"""NATS settings and their enabled/disabled discriminated union."""

from typing import Annotated, Literal

from pydantic import Discriminator

from .base import Disabled, Integration


class NATSSettings[Enable: bool = Literal[True]](Integration[Enable]):
    url: str


NATSSection = Annotated[Disabled | NATSSettings, Discriminator("enable")]
