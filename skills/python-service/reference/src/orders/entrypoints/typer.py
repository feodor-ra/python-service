"""The package's ONE console command (`orders = orders.entrypoints.typer:main`).

The command modules are plain functions with no reference to this file, so this module imports
them at its own top level and registers them explicitly; no cycle, no lazy import, and every
command is registered regardless of import order. `main()` only runs the CLI; `Dockerfile` uses
`orders` as ENTRYPOINT and the subcommand as CMD.
"""

from typer import Typer

from orders.entrypoints import fastapi, faststream, migrate

app = Typer(name="orders", no_args_is_help=True, pretty_exceptions_enable=False)

_COMMANDS = (
    ("serve", fastapi.serve),
    ("consume", faststream.consume),
    ("migrate", migrate.migrate),
)


def register_commands() -> None:
    """Register every command once; a repeated call adds nothing."""
    registered = {command.name for command in app.registered_commands}
    for name, command in _COMMANDS:
        if name not in registered:
            app.command(name)(command)


def main() -> None:
    register_commands()
    app()
