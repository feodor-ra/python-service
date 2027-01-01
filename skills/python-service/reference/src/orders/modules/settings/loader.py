"""Read and validate the configuration cascade (declared in `Settings.settings_customise_sources`).

Settings are read when a process starts and once more when the application's lifespan
initialises — two reads, no cache. A configuration error stops the process with a clear message.
"""

from pathlib import Path

from pydantic import ValidationError

from .settings import DEFAULT_FILE, LOCAL_FILE, Settings


def load_settings() -> Settings:
    try:
        return Settings.model_validate({})
    except ValidationError as exc:
        directory = Path.cwd()
        msg = (
            f"invalid configuration ({directory / LOCAL_FILE}, {directory / DEFAULT_FILE}; env or .env): "
            f"{exc.error_count()} error(s)"
        )
        raise SystemExit(msg) from exc
