"""Consumer listener settings."""

from .base import BaseSettingsModel


class ConsumerSettings(BaseSettingsModel):
    """HTTP listener of the consumer process (health endpoints only)."""

    host: str
    port: int
