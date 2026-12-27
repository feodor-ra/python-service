"""Base classes of the configuration model.

`Integration` is the ONE generic base of every integration section: its `enable` Literal is the
discriminator. `Disabled` is the single `enable: Literal[False]` branch, reused by every section
(it declares nothing else); an enabled section subclasses `Integration[Literal[True]]` and
REDECLARES `enable: Literal[True]` (so Pydantic sees exactly one discriminator value per branch).
"""

from typing import Literal

from pydantic import BaseModel, ConfigDict


class Integration[Enable: bool](BaseModel):
    """A component that a pod may switch off. Enabled sections reject unknown keys (a typo must
    fail at load time); the shared `Disabled` branch ignores leftovers inherited from defaults."""

    model_config = ConfigDict(extra="forbid")

    enable: Enable


class Disabled(Integration[Literal[False]]):
    """The single `off` branch shared by every integration section."""

    model_config = ConfigDict(extra="ignore")

    enable: Literal[False] = False
