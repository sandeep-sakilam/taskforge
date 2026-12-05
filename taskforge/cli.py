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


@cli.command("capability-map")
@PROFILE_OPT
@RUN_ID_OPT
@EXEC_OPT
@click.option("--no-coverage", is_flag=True, help="Skip the coverage-based test map.")
def capability_map_cmd(
    profile_path: Path, run_id: str, exec_mode: str | None, no_coverage: bool
) -> None:
    """Build the capability map (API inventory, extension points, test map)."""
    from taskforge.capability_map import build_capability_map
    from taskforge.context import RunContext

    ctx = RunContext.create(profile_path, run_id, load_settings(), exec_mode)
    cmap = build_capability_map(ctx, with_coverage=not no_coverage)
    n_cls = sum(len(m["classes"]) for m in cmap["modules"].values())
    n_fn = sum(len(m["functions"]) for m in cmap["modules"].values())
    click.echo(
        f"{len(cmap['modules'])} modules, {n_cls} classes, {n_fn} functions, "
        f"{len(cmap['tests']['source_to_tests'])} source files with test coverage"
    )


@cli.command()
@PROFILE_OPT
@RUN_ID_OPT
@EXEC_OPT
@click.option("--backend", type=click.Choice(BACKENDS), default=None, help="Model backend.")
@click.option("--candidates", default=16, show_default=True, help="Candidates to generate.")
@click.option("--count", default=5, show_default=True, help="Tasks to select.")
def ideate(
    profile_path: Path,
    run_id: str,
    exec_mode: str | None,
    backend: str | None,
    candidates: int,
    count: int,
) -> None:
    """Generate candidates, filter them and select a diverse set."""
    from taskforge.context import RunContext
    from taskforge.ideation import run_ideation

    ctx = RunContext.create(profile_path, run_id, load_settings(backend=backend), exec_mode)
    record = run_ideation(ctx, count=candidates, k=count)
    click.echo(
        f"{record['generated']} generated, {record['after_filter']} after filters; "
        f"selected: {', '.join(record['selected'])}"
    )
    for drop in record["dropped"]:
        click.echo(f"  dropped {drop['id']}: {'; '.join(drop['reasons'])}")


@cli.command()
@PROFILE_OPT
@RUN_ID_OPT
@EXEC_OPT
@click.option("--backend", type=click.Choice(BACKENDS), default=None, help="Model backend.")
@click.option("--task", "task_ids", multiple=True, help="Candidate id (default: all selected).")
def spec(
    profile_path: Path,
    run_id: str,
    exec_mode: str | None,
    backend: str | None,
    task_ids: tuple[str, ...],
) -> None:
    """Write feature specs and render instruction.md for selected candidates."""
    from taskforge.context import RunContext
    from taskforge.ideation import Candidate, load_selection
    from taskforge.spec import write_spec

    ctx = RunContext.create(profile_path, run_id, load_settings(backend=backend), exec_mode)
    selection = load_selection(ctx.run_dir)
    for task_id in task_ids or selection["selected"]:
        card = Candidate.model_validate(selection["cards"][task_id])
        result = write_spec(ctx, card)
        click.echo(f"{task_id}: {len(result.requirements)} requirements")


@cli.command()
@PROFILE_OPT
@RUN_ID_OPT
@EXEC_OPT
@click.option("--backend", type=click.Choice(BACKENDS), default=None, help="Model backend.")
@click.option("--task", "task_ids", multiple=True, help="Task id (default: all selected).")
def implement(
    profile_path: Path,
    run_id: str,
    exec_mode: str | None,
    backend: str | None,
    task_ids: tuple[str, ...],
) -> None:
    """Run the implementer agent for specified tasks."""
    from taskforge.context import RunContext
    from taskforge.ideation import load_selection
    from taskforge.implementer import implement as run_implementer
    from taskforge.implementer import source_line_count
    from taskforge.spec import load_spec

    ctx = RunContext.create(profile_path, run_id, load_settings(backend=backend), exec_mode)
    for task_id in task_ids or load_selection(ctx.run_dir)["selected"]:
        patch = run_implementer(ctx, load_spec(ctx.run_dir, task_id))
        click.echo(f"{task_id}: {source_line_count(ctx.profile, patch)} source lines changed")


@cli.command("write-tests")
@PROFILE_OPT
@RUN_ID_OPT
@EXEC_OPT
@click.option("--backend", type=click.Choice(BACKENDS), default=None, help="Model backend.")
@click.option("--task", "task_ids", multiple=True, help="Task id (default: all selected).")
def write_tests_cmd(
    profile_path: Path,
    run_id: str,
    exec_mode: str | None,
    backend: str | None,
    task_ids: tuple[str, ...],
) -> None:
    """Run the blind test writer for specified tasks."""
    from taskforge.context import RunContext
    from taskforge.ideation import load_selection
    from taskforge.spec import load_spec
    from taskforge.testwriter import requirement_tags, write_tests

    ctx = RunContext.create(profile_path, run_id, load_settings(backend=backend), exec_mode)
    for task_id in task_ids or load_selection(ctx.run_dir)["selected"]:
        content = write_tests(ctx, load_spec(ctx.run_dir, task_id))
        click.echo(f"{task_id}: {len(requirement_tags(content))} tests")


def main() -> None:
    """Console-script entry point."""
    cli()


if __name__ == "__main__":
    main()
