"""`orders migrate`: apply Alembic migrations (`upgrade head` by default, `--downgrade` to base).

Alembic is configured IN-PROCESS from the packaged migrations directory, so the command works
from an installed package and needs no `alembic.ini` on disk. The database must be enabled.
"""

from importlib.resources import files
from typing import Annotated

from alembic import command
from alembic.config import Config
from typer import Option

from orders.dependencies.settings import get_settings

from .typer import app


def alembic_config() -> Config:
    config = Config()
    config.set_main_option("script_location", str(files("orders") / "modules" / "database" / "migrations"))
    return config


@app.command()
def migrate(
    downgrade: Annotated[bool, Option("--downgrade", help="Roll back to base instead of upgrading.")] = False,
) -> None:
    if not get_settings().database.enable:
        msg = "`migrate` needs the database: set database.enable=true"
        raise SystemExit(msg)
    config = alembic_config()
    if downgrade:
        command.downgrade(config, "base")
    else:
        command.upgrade(config, "head")
