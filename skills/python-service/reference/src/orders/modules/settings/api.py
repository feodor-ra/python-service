"""HTTP API listener settings."""

from .base import BaseSettingsModel


class APISettings(BaseSettingsModel):
    """HTTP listener of the service (host/port) and the proxies whose X-Forwarded-For is trusted."""

    host: str
    port: int
    trusted_proxies: list[str] | None = None
