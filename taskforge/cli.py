"""TaskForge command-line interface."""

from __future__ import annotations

from pathlib import Path

import click

from taskforge import __version__
from taskforge.config import BACKENDS, load_settings
from taskforge.execution import EXEC_MODES

PROFILE_OPT = click.option(
    "--profile",
    "profile_path",
    type=click.Path(exists=True, dir_okay=False, path_type=Path),
    required=True,
    help="Repository profile YAML.",
)
RUN_ID_OPT = click.option("--run-id", required=True, help="Run identifier (folder under runs/).")
EXEC_OPT = click.option(
    "--exec-mode",
    type=click.Choice(EXEC_MODES),
    default=None,
    help="Container runs: live (record), fresh (re-run) or replay (recorded only).",
)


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


@cli.command()
@PROFILE_OPT
@RUN_ID_OPT
@EXEC_OPT
def intake(profile_path: Path, run_id: str, exec_mode: str | None) -> None:
    """Clone at the base commit, build the image, baseline the suite."""
    from taskforge.context import RunContext
    from taskforge.intake import run_intake

    ctx = RunContext.create(profile_path, run_id, load_settings(), exec_mode)
    record = run_intake(ctx)
    click.echo(
        f"base {record['base_commit']}: {record['regression_count']} regression tests, "
        f"{len(record['flaky'])} flaky, {len(record['skipped'])} skipped"
    )


def main() -> None:
    """Console-script entry point."""
    cli()


if __name__ == "__main__":
    main()
