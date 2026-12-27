"""The settings dependency: one plain function, read every time it is called — no cache."""

from pathlib import Path

import pytest

from orders.dependencies import settings as settings_dependency
from orders.modules.settings import Settings


def test_get_settings_reads_the_cascade_every_time(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.chdir(tmp_path)  # no configure.yaml -> packaged defaults
    first = settings_dependency.get_settings()
    second = settings_dependency.get_settings()
    assert isinstance(first, Settings) and isinstance(second, Settings)
    assert first is not second  # two reads, no shared mutable state
    assert first.log_level == second.log_level


def test_override_settings_reaches_every_reader(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, make_settings) -> None:

    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(settings_dependency, "load_settings", lambda: make_settings(logLevel="debug"))
    assert settings_dependency.get_settings().log_level == "debug"
