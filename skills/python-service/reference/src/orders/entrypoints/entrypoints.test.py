"""Entry points are tested through Typer's runner with the process-launching calls substituted:
the contract under test is 'validate the configuration BEFORE opening anything, then launch'."""

from collections.abc import Callable
from pathlib import Path

import pytest
from typer.testing import CliRunner, Result

from orders.modules.settings import Disabled, PostgresDatabaseSettings, Settings

from . import fastapi as serve_module
from . import faststream as consume_module
from . import migrate as migrate_module
from .typer import app, register_commands

runner = CliRunner()


def _invoke(args: list[str]) -> Result:
    register_commands()  # what `main()` does before running the CLI
    result: Result = runner.invoke(app, args)
    return result


def test_help_lists_every_subcommand() -> None:
    result = _invoke(["--help"])
    assert result.exit_code == 0
    for name in ("serve", "consume", "migrate"):
        assert name in result.output


def test_serve_refuses_a_disabled_database_before_launching(
    monkeypatch: pytest.MonkeyPatch,
    override_settings: Callable[[Settings], Settings],
    make_settings: Callable[..., Settings],
    disabled: Disabled,
) -> None:
    launched: list[object] = []
    monkeypatch.setattr(serve_module, "run", lambda *_args, **k: launched.append(k))
    override_settings(make_settings(database=disabled))
    result = _invoke(["serve"])
    assert result.exit_code != 0
    assert "database.enable=true" in str(result.exception)
    assert launched == []


def test_serve_launches_uvicorn_with_settings(
    monkeypatch: pytest.MonkeyPatch,
    override_settings: Callable[[Settings], Settings],
    make_settings: Callable[..., Settings],
    postgres_settings: PostgresDatabaseSettings,
) -> None:
    launched: list[dict[str, object]] = []
    monkeypatch.setattr(serve_module, "run", lambda *_args, **k: launched.append(k))
    settings = override_settings(make_settings(database=postgres_settings))
    result = _invoke(["serve"])
    assert result.exit_code == 0, result.output
    assert launched[0]["host"] == settings.api.host and launched[0]["port"] == settings.api.port
    assert launched[0]["lifespan"] == "on"


def test_consume_lists_every_disabled_integration(
    monkeypatch: pytest.MonkeyPatch,
    override_settings: Callable[[Settings], Settings],
    make_settings: Callable[..., Settings],
    disabled: Disabled,
) -> None:
    launched: list[object] = []
    monkeypatch.setattr(consume_module, "run", lambda *_args, **k: launched.append(k))
    override_settings(make_settings(database=disabled, nats=disabled))
    result = _invoke(["consume"])
    assert result.exit_code != 0
    assert "database, nats" in str(result.exception)
    assert launched == []


def test_migrate_refuses_a_disabled_database(
    monkeypatch: pytest.MonkeyPatch,
    override_settings: Callable[[Settings], Settings],
    make_settings: Callable[..., Settings],
    disabled: Disabled,
) -> None:
    calls: list[str] = []
    monkeypatch.setattr(migrate_module.command, "upgrade", lambda *_args, **_kwargs: calls.append("upgrade"))
    override_settings(make_settings(database=disabled))
    result = _invoke(["migrate"])
    assert result.exit_code != 0
    assert calls == []


def test_migrate_runs_upgrade_and_downgrade(
    monkeypatch: pytest.MonkeyPatch,
    override_settings: Callable[[Settings], Settings],
    make_settings: Callable[..., Settings],
    postgres_settings: PostgresDatabaseSettings,
) -> None:
    calls: list[tuple[str, str]] = []
    monkeypatch.setattr(migrate_module.command, "upgrade", lambda _cfg, rev: calls.append(("upgrade", rev)))
    monkeypatch.setattr(migrate_module.command, "downgrade", lambda _cfg, rev: calls.append(("downgrade", rev)))
    override_settings(make_settings(database=postgres_settings))
    assert _invoke(["migrate"]).exit_code == 0
    assert _invoke(["migrate", "--downgrade"]).exit_code == 0
    assert calls == [("upgrade", "head"), ("downgrade", "base")]


def test_alembic_config_points_into_the_package() -> None:
    location = Path(migrate_module.alembic_config().get_main_option("script_location", ""))
    assert location.is_dir() and (location / "env.py").is_file()


def test_disabled_is_the_single_off_branch() -> None:
    assert Disabled(enable=False).enable is False


def test_main_registers_every_command_once_and_runs(monkeypatch: pytest.MonkeyPatch) -> None:
    """`main()` is the console-script target: it registers every command, then runs Typer."""
    from orders.entrypoints import typer as typer_module

    ran: list[str] = []
    monkeypatch.setattr(typer_module.app, "registered_commands", [])
    monkeypatch.setattr(type(typer_module.app), "__call__", lambda *_args, **_kwargs: ran.append("app"))
    typer_module.main()
    typer_module.register_commands()  # idempotent: a second registration adds nothing
    assert ran == ["app"]
    assert [command.name for command in typer_module.app.registered_commands] == ["serve", "consume", "migrate"]


def test_consume_launches_uvicorn_with_settings(
    monkeypatch: pytest.MonkeyPatch, override_settings: Callable[[Settings], Settings], settings: Settings
) -> None:
    launched = []
    monkeypatch.setattr(consume_module, "run", lambda *_args, **kwargs: launched.append(kwargs))
    override_settings(settings)
    result = _invoke(["consume"])
    assert result.exit_code == 0, result.exception
    assert launched[0]["lifespan"] == "on"
