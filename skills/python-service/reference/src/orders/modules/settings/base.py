"""Shared bases of the settings models and the disabled branch of integration sections."""

from typing import Literal

from pydantic import BaseModel, ConfigDict


class BaseSettingsModel(BaseModel):
    """Every settings model rejects unknown keys: a typo must fail at load time."""

    model_config = ConfigDict(extra="forbid")


class Integration[Enable: bool](BaseSettingsModel):
    """A component that a pod may switch off. An enabled model defaults its flag type parameter to
    Literal[True]; the flag value itself remains required in both branches."""

    enable: Enable


class Disabled(Integration[Literal[False]]):
    """The single `off` branch shared by every integration section.

    `extra="ignore"` lets a section be switched off while its other keys stay in YAML or env;
    the enabled models keep `extra="forbid"` through `BaseSettingsModel`.
    """

    model_config = ConfigDict(extra="ignore")
