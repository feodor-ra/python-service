"""Read and validate the configuration cascade (declared in `Settings.settings_customise_sources`).

Settings are read when a process starts and once more when the application's lifespan
initialises — two reads, no cache. A configuration error stops the process with a clear message.
"""

from pathlib import Path

from pydantic import ValidationError

from .settings import LOCAL_FILE, Settings


def load_settings() -> Settings:
    try:
        return Settings()
    except ValidationError as exc:
        msg = (
            f"invalid configuration ({Path.cwd() / LOCAL_FILE}, packaged defaults or env): {exc.error_count()} error(s)"
        )
        raise SystemExit(msg) from exc
