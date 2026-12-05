"""TaskForge command-line interface."""

from __future__ import annotations

import click

from taskforge import __version__
from taskforge.config import BACKENDS, load_settings


@click.group(context_settings={"help_option_names": ["-h", "--help"]})
@click.version_option(__version__, prog_name="taskforge")
def cli() -> None:
    """TaskForge: turn a real repository into verified Harbor feature tasks."""


@cli.command()
@click.option("--backend", type=click.Choice(BACKENDS), default=None, help="Model backend.")
def doctor(backend: str | None) -> None:
    """Show resolved settings (never prints secrets)."""
    settings = load_settings(backend=backend)
    click.echo(f"taskforge {__version__}")
    click.echo(f"model backend: {settings.backend}")
    click.echo(f"api key present: {'yes' if settings.api_key else 'no'}")
    click.echo(f"budget (USD): {settings.budget_usd:g}")
    click.echo(f"exec mode: {settings.exec_mode}")


def main() -> None:
    """Console-script entry point."""
    cli()


if __name__ == "__main__":
    main()
