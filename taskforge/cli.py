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


@cli.command("issues")
@PROFILE_OPT
@click.option(
    "--out",
    type=click.Path(dir_okay=False, path_type=Path),
    required=True,
    help="Write the snapshot (JSON) here.",
)
@click.option("--limit", default=200, show_default=True, help="Most open issues to keep.")
def issues_cmd(profile_path: Path, out: Path, limit: int) -> None:
    """Snapshot the open issues of the profile's upstream repository (GitHub API, no key
    needed; GITHUB_TOKEN raises the rate limit), for `taskforge run --issues`."""
    from taskforge.hashing import write_json
    from taskforge.issues import fetch_issues, prompt_issues
    from taskforge.profile import load_profile

    snapshot = fetch_issues(load_profile(profile_path).repo_url, limit=limit)
    write_json(out, snapshot.model_dump())
    click.echo(
        f"wrote {out}: {len(snapshot.issues)} open issues, "
        f"{len(prompt_issues(snapshot))} feature requests"
    )


@cli.command("run")
@PROFILE_OPT
@RUN_ID_OPT
@EXEC_OPT
@click.option("--backend", type=click.Choice(BACKENDS), default=None, help="Model backend.")
@click.option("--count", default=5, show_default=True, help="Tasks to accept.")
@click.option("--candidates", default=16, show_default=True, help="Ideation candidates.")
@click.option("--no-harbor", is_flag=True, help="Read G2-G4 from evidence instead of Harbor.")
@click.option("--publish/--no-publish", default=True, help="Copy accepted tasks to tasks/.")
@click.option(
    "--avoid-prior",
    is_flag=True,
    help="Tell ideation about earlier runs' candidates on this base and filter them out.",
)
@click.option(
    "--issues",
    "issues_file",
    type=click.Path(exists=True, dir_okay=False, path_type=Path),
    default=None,
    help="Ground ideation in this snapshot of open upstream issues (see `taskforge issues`).",
)
@click.option(
    "--fetch-issues",
    is_flag=True,
    help="Fetch the open upstream issues now (GitHub API) and ground ideation in them.",
)
def run_cmd(
    profile_path: Path,
    run_id: str,
    exec_mode: str | None,
    backend: str | None,
    count: int,
    candidates: int,
    no_harbor: bool,
    publish: bool,
    avoid_prior: bool,
    issues_file: Path | None,
    fetch_issues: bool,
) -> None:
    """Run the whole pipeline: intake to validated task packages."""
    from taskforge.context import RunContext
    from taskforge.ideation import record_prior
    from taskforge.pipeline import publish as publish_tasks
    from taskforge.pipeline import run_pipeline

    ctx = RunContext.create(profile_path, run_id, load_settings(backend=backend), exec_mode)
    if avoid_prior:
        prior = record_prior(ctx)
        click.echo(f"avoiding {len(prior)} candidates of earlier runs", err=True)
    if issues_file is not None or fetch_issues:
        from taskforge.issues import (
            fetch_issues as fetch,
        )
        from taskforge.issues import (
            load_snapshot_file,
            prompt_issues,
            record_issues,
        )

        snapshot = record_issues(
            ctx.run_dir,
            load_snapshot_file(issues_file) if issues_file else fetch(ctx.profile.repo_url),
        )
        click.echo(
            f"grounding ideation in {len(prompt_issues(snapshot))} open feature requests "
            f"({snapshot.source}, {snapshot.fetched_at})",
            err=True,
        )
    summary = run_pipeline(
        ctx,
        count,
        harbor=not no_harbor,
        candidates=candidates,
        log=lambda m: click.echo(m, err=True),
    )
    click.echo(f"accepted: {summary['accepted']}")
    click.echo(f"rejected: {summary['rejected']}")
    if publish and summary["accepted"]:
        for path in publish_tasks(ctx, summary["accepted"]):
            click.echo(f"published {path}")
    from taskforge.report import build_report

    build_report(ctx, published=publish)
    click.echo(f"report: {ctx.run_dir / 'report' / 'index.html'}")


@cli.command("publish")
@PROFILE_OPT
@RUN_ID_OPT
def publish_cmd(profile_path: Path, run_id: str) -> None:
    """Copy a run's accepted task folders to tasks/<repo>-<tag>/."""
    from taskforge.context import RunContext
    from taskforge.hashing import read_json
    from taskforge.pipeline import publish

    ctx = RunContext.create(profile_path, run_id, load_settings(), "replay")
    accepted = read_json(ctx.run_dir / "pipeline.json")["accepted"]
    for path in publish(ctx, accepted):
        click.echo(f"published {path}")


@cli.command("report")
@PROFILE_OPT
@RUN_ID_OPT
@click.option("--published", is_flag=True, help="Read task folders from tasks/.")
@click.option(
    "--evidence",
    type=click.Path(dir_okay=False, path_type=Path),
    default=None,
    help="Also write EVIDENCE.md to this path.",
)
def report_cmd(profile_path: Path, run_id: str, published: bool, evidence: Path | None) -> None:
    """Write runs/<run-id>/report/index.html (and optionally EVIDENCE.md) for a run."""
    from taskforge.context import RunContext
    from taskforge.report import build_report

    ctx = RunContext.create(profile_path, run_id, load_settings(), "replay")
    data = build_report(ctx, published=published, evidence_path=evidence)
    click.echo(
        f"{len(data['accepted'])} accepted; report at {ctx.run_dir / 'report' / 'index.html'}"
    )


@cli.command("stats")
@click.argument("run_ids", nargs=-1)
@click.option(
    "--out",
    type=click.Path(dir_okay=False, path_type=Path),
    default=None,
    help="Write the Markdown table here (default: print it).",
)
def stats_cmd(run_ids: tuple[str, ...], out: Path | None) -> None:
    """Yield and cost statistics of committed runs (all runs when none is named)."""
    from taskforge.stats import all_stats, render_markdown

    text = render_markdown(all_stats(load_settings().root, list(run_ids) or None))
    if out is None:
        click.echo(text, nl=False)
    else:
        out.write_text(text, encoding="utf-8")
        click.echo(f"wrote {out}")


@cli.command("package")
@PROFILE_OPT
@RUN_ID_OPT
@click.option("--task", "task_ids", multiple=True, required=True, help="Task id.")
@click.option(
    "--dest",
    type=click.Path(file_okay=False, path_type=Path),
    default=None,
    help="Parent folder for the task folders (default: runs/<run-id>/packages).",
)
def package_cmd(
    profile_path: Path, run_id: str, task_ids: tuple[str, ...], dest: Path | None
) -> None:
    """Write Harbor task folders from a run's latest spec, patch and tests."""
    from taskforge.package import assemble_inputs, task_slug, write_task
    from taskforge.profile import load_profile
    from taskforge.repo import ensure_clone

    settings = load_settings()
    profile = load_profile(profile_path)
    run_dir = settings.root / "runs" / run_id
    parent = dest or run_dir / "packages"
    repo_dir = None
    if profile.repo_url.startswith("file://"):
        repo_dir = ensure_clone(
            profile.repo_url, settings.work_dir / "repos" / profile.name, profile.base_commit
        )
    for task_id in task_ids:
        inputs = assemble_inputs(run_dir, profile, task_id)
        out = write_task(profile, inputs, parent / task_slug(task_id), repo_dir)
        click.echo(
            f"{out}: {len(inputs.fail_to_pass)} fail-to-pass, "
            f"{len(inputs.pass_to_pass)} pass-to-pass"
        )


@cli.command("validate")
@click.argument("paths", nargs=-1, type=click.Path(exists=True, file_okay=False, path_type=Path))
@click.option(
    "--jobs",
    type=click.Path(file_okay=False, path_type=Path),
    default=Path("jobs/validate"),
    show_default=True,
    help="Where Harbor writes its job folders.",
)
def validate_cmd(paths: tuple[Path, ...], jobs: Path) -> None:
    """Run the organisers' nop and oracle Harbor commands on every task under PATHS."""
    from taskforge.validate import find_tasks, format_table, validate_task

    settings = load_settings()
    tasks = sorted({t for p in (paths or (Path("tasks"),)) for t in find_tasks(p)})
    if not tasks:
        click.echo("no task folders found; nothing to validate")
        return
    results = []
    for task in tasks:
        click.echo(f"validating {task} ...", err=True)
        results.append(validate_task(task.resolve(), jobs.resolve(), settings.extra_ca_file))
    click.echo(format_table(results))
    failed = [r for r in results if not r.ok]
    click.echo(f"{len(results) - len(failed)}/{len(results)} tasks passed")
    if failed:
        raise SystemExit(1)


@cli.command("reproduce")
@click.argument("paths", nargs=-1, type=click.Path(exists=True, file_okay=False, path_type=Path))
@click.option(
    "--package-only",
    is_flag=True,
    help="Only re-package from the recorded run folders (skip the full replay).",
)
@click.option(
    "--prune-cache",
    is_flag=True,
    help="After a successful replay, delete cache entries the replay did not use.",
)
def reproduce_cmd(paths: tuple[Path, ...], package_only: bool, prune_cache: bool) -> None:
    """Replay committed runs and compare the regenerated tasks byte for byte."""
    import tomllib

    from taskforge.reproduce import prune_cache as prune
    from taskforge.reproduce import replay_calibration, replay_run, reproduce_task
    from taskforge.validate import find_tasks

    settings = load_settings()
    tasks = sorted({t for p in (paths or (Path("tasks"),)) for t in find_tasks(p)})
    if not tasks:
        click.echo("no task folders found; nothing to reproduce")
        return
    failed = 0
    llm_keys: set[str] = set()
    exec_keys: set[str] = set()
    click.echo("1. re-packaging from the recorded run folders")
    for task in tasks:
        res = reproduce_task(task, settings.root)
        click.echo(f"   {'OK  ' if res.ok else 'DIFF'} {task}")
        for line in res.differences:
            click.echo(f"         {line}")
        failed += not res.ok
    if not package_only:
        by_run: dict[str, list[Path]] = {}
        for task in tasks:
            meta = tomllib.loads((task / "task.toml").read_text(encoding="utf-8"))["metadata"]
            by_run.setdefault(meta["run_id"], []).append(task.resolve())
        for run_id, dirs in sorted(by_run.items()):
            click.echo(f"2. replaying run {run_id} from the recorded model calls and containers")
            result = replay_run(
                settings.root.resolve(), run_id, dirs, log=lambda m: click.echo(f"   {m}")
            )
            if result.error:
                click.echo(f"   FAILED: {result.error}")
            if result.accepted != result.expected:
                click.echo(f"   accepted {result.accepted}, expected {result.expected}")
            for res in result.tasks:
                click.echo(f"   {'OK  ' if res.ok else 'DIFF'} {res.task_dir.name}")
                for line in res.differences:
                    click.echo(f"         {line}")
            failed += not result.ok
            llm_keys |= result.llm_keys
            exec_keys |= result.exec_keys
            if (settings.root / "runs" / run_id / "calibration.json").is_file():
                click.echo(f"3. replaying the difficulty calibration of run {run_id}")
                calib = replay_calibration(settings.root.resolve(), run_id, dirs)
                for line in calib.differences:
                    click.echo(f"   DIFF {line}")
                click.echo(
                    f"   {calib.attempts - len(calib.differences)}/{calib.attempts} "
                    "attempts replayed identically"
                )
                failed += not calib.ok
                llm_keys |= calib.llm_keys
                exec_keys |= calib.exec_keys
    total = len(tasks)
    if prune_cache and not failed and not package_only:
        n_llm, n_exec = prune(settings.cache_dir, llm_keys, exec_keys)
        click.echo(f"pruned {n_llm} model and {n_exec} container cache entries")
    if failed:
        click.echo(f"reproduce FAILED ({failed} problem(s))")
        raise SystemExit(1)
    click.echo(f"{total}/{total} tasks reproduced byte-identically")


@cli.command("calibrate")
@click.argument("paths", nargs=-1, type=click.Path(exists=True, file_okay=False, path_type=Path))
@click.option("-k", "k", type=int, default=3, show_default=True, help="Attempts per task.")
def calibrate_cmd(paths: tuple[Path, ...], k: int) -> None:
    """Difficulty calibration (G14): independent solver attempts on each task under PATHS,
    graded through Harbor, failures triaged; then re-package the tasks with their difficulty.
    Uses the model layer (budget and cache) and Docker."""
    import tomllib

    from taskforge.calibration import calibrate_run
    from taskforge.context import RunContext
    from taskforge.package import assemble_inputs, write_task
    from taskforge.pipeline import package_dir
    from taskforge.validate import find_tasks

    settings = load_settings()
    tasks = sorted({t.resolve() for p in (paths or (Path("tasks"),)) for t in find_tasks(p)})
    by_run: dict[tuple[str, str], list[Path]] = {}
    for task in tasks:
        meta = tomllib.loads((task / "task.toml").read_text(encoding="utf-8"))["metadata"]
        by_run.setdefault((meta["profile"], meta["run_id"]), []).append(task)
    for (profile_name, run_id), dirs in sorted(by_run.items()):
        profile_path = settings.root / "profiles" / f"{profile_name}.yaml"
        ctx = RunContext.create(profile_path, run_id, settings)
        click.echo(f"calibrating {len(dirs)} task(s) of run {run_id} (k={k})")
        data = calibrate_run(ctx, dirs, k, log=lambda m: click.echo(f"   {m}"))
        for task in dirs:
            meta = tomllib.loads((task / "task.toml").read_text(encoding="utf-8"))["metadata"]
            inputs = assemble_inputs(ctx.run_dir, ctx.profile, meta["task_id"])
            for dest in (task, package_dir(ctx, meta["task_id"])):
                write_task(ctx.profile, inputs, dest)
            entry = data["tasks"][meta["task_id"]]
            click.echo(
                f"   {task.name}: {entry['solved']}/{entry['k']} solved, {entry['difficulty']}"
            )


@cli.command("demo")
@click.option("--run-id", default=None, help="Committed run (default: that of the first task).")
def demo_cmd(run_id: str | None) -> None:
    """Replay the first task of a committed run end to end (no keys, no Docker)."""
    import tomllib

    from taskforge.reproduce import replay_run
    from taskforge.validate import find_tasks

    settings = load_settings()

    def run_of(task: Path) -> str:
        meta = tomllib.loads((task / "task.toml").read_text(encoding="utf-8"))["metadata"]
        return str(meta["run_id"])

    every = find_tasks(Path("tasks"))
    if run_id is None and every:
        run_id = run_of(every[0])
    tasks = [t for t in every if run_of(t) == run_id]
    if not tasks or run_id is None:
        raise click.ClickException(f"no committed tasks from run {run_id}")
    result = replay_run(
        settings.root.resolve(),
        run_id,
        [t.resolve() for t in tasks],
        log=lambda m: click.echo(f"  {m}"),
        count=1,
    )
    for res in result.tasks:
        if res.task_dir.name in {t.replace("_", "-") for t in result.accepted}:
            click.echo(
                f"{'OK  ' if res.ok else 'DIFF'} {res.task_dir} regenerated byte-identically"
            )
    if result.error:
        raise click.ClickException(result.error)


def main() -> None:
    """Console-script entry point."""
    cli()


if __name__ == "__main__":
    main()
