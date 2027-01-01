"""The package's ONE console command (`orders = orders.entrypoints.typer:main`).

Every entry-point module imports this `app` and registers its own command. `main()` imports the
command modules explicitly (so every command is registered regardless of import order) and runs
the CLI; `Dockerfile` uses `orders` as ENTRYPOINT and the subcommand as CMD.
"""

from typer import Typer

app = Typer(name="orders", no_args_is_help=True, pretty_exceptions_enable=False)


__all__ = ("app", "main")


def main() -> None:
    from orders.entrypoints import fastapi, faststream, migrate  # ruff: ignore[unused-import, import-outside-top-level]  # registers the commands

    app()
