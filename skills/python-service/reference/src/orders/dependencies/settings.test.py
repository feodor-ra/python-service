"""The settings dependency: one plain function, read every time it is called — no cache."""

from collections.abc import Callable
from pathlib import Path

import pytest

from orders.modules.settings import Settings

from . import settings as settings_dependency


def test_get_settings_reads_the_cascade_every_time(configuration_dir: Path) -> None:
    first = settings_dependency.get_settings()
    second = settings_dependency.get_settings()
    assert isinstance(first, Settings) and isinstance(second, Settings)
    assert first is not second  # two reads, no shared mutable state
    assert first.log_level == second.log_level


def test_override_settings_reaches_every_reader(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, make_settings: Callable[..., Settings]
) -> None:

    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(settings_dependency, "load_settings", lambda: make_settings(log_level="debug"))
    assert settings_dependency.get_settings().log_level == "debug"
