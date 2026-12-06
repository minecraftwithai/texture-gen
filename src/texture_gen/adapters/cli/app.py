"""Typer application behind the ``texgen`` command (stub until SPEC-012)."""

from importlib.metadata import version
from typing import Annotated

import typer

app = typer.Typer(
    name="texgen",
    help="Minecraft-style texture generator. Commands arrive in SPEC-012.",
    no_args_is_help=True,
    add_completion=False,
)


def _print_version(value: bool) -> None:
    if value:
        typer.echo(f"texgen {version('texture-gen')}")
        raise typer.Exit


@app.callback()
def root(
    show_version: Annotated[
        bool,
        typer.Option(
            "--version",
            help="Show the version and exit.",
            callback=_print_version,
            is_eager=True,
        ),
    ] = False,
) -> None:
    """Minecraft-style texture generator. Commands arrive in SPEC-012."""


def main() -> None:
    """Run the ``texgen`` CLI (console-script entry point)."""
    app()
