"""Difficulty calibration (G14, diagnostic): independent coding-agent attempts graded by Harbor.

For each shipped task, an independent solver agent gets only `instruction.md` and a clean
checkout at the base commit. It is the pipeline's own agent loop under the
`independent_solver` role, so every model call goes through the model layer (budget, cache,
replay). It never sees the spec, the reference solution or the hidden tests. Each attempt's
patch is graded through Harbor: the attempt's patch is put in a copy of the task as
`solution/solution.patch`, and Harbor's oracle agent applies it before the task's own
verifier runs. A failed attempt is triaged by a model as a spec gap, genuinely hard, or an
agent error.

Results are recorded in `runs/<run>/calibration/` (patches, gradings, triage, model cost)
and summarised in `runs/<run>/calibration.json`. That file is a recorded input of the run,
like `upstream.json`: packaging reads it for `task.toml`'s difficulty and `evidence/G14.json`,
so `make reproduce` stays byte-exact without Docker.
"""

from __future__ import annotations

import shutil
import tempfile
import tomllib
from collections.abc import Callable
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, Field

from taskforge.agent import TreeTools, run_agent
from taskforge.context import RunContext
from taskforge.hashing import read_json, write_json
from taskforge.implementer import ContainerTools, ImplementationSummary, write_guard
from taskforge.models import ModelClient, ModelError, make_client
from taskforge.models.base import BudgetExceeded, ReplayMiss
from taskforge.package import task_test_file
from taskforge.prompts import render_prompt
from taskforge.repo import checkout_tree, diff_worktree, ensure_clone

SOLVER_ROLE = "independent_solver"
TRIAGE_ROLE = "triage"
SOLVER_MAX_TURNS = 40
TRIAGE_LOG_CHARS = 6_000
# Rejects a submission that left the checkout unchanged. Only fires when the change is empty,
# so attempts that submitted a change replay unchanged.
EMPTY_CHANGE = (
    "Your checkout has no changes. Code run with the snippet or test tools runs in a "
    "throwaway copy and its edits are discarded; change files with `write_file` or "
    "`replace_in_file`, then submit."
)


class TriageVerdict(BaseModel):
    category: Literal["spec_gap", "genuinely_hard", "agent_error"]
    reason: str = Field(description="One to three sentences, quoting the description or test.")


def difficulty_label(solved: int, k: int) -> str:
    """easy (all attempts solve it), medium (most), hard (some), very hard (none)."""
    if k == 0:
        return "not yet calibrated"
    rate = solved / k
    if rate == 1.0:
        return "easy"
    if rate >= 0.5:
        return "medium"
    if rate > 0.0:
        return "hard"
    return "very hard"


def calibration_dir(run_dir: Path) -> Path:
    return run_dir / "calibration"


def load_calibration(run_dir: Path) -> dict[str, Any]:
    """The recorded calibration of a run ({} when the run was not calibrated)."""
    path = run_dir / "calibration.json"
    if not path.is_file():
        return {}
    value = read_json(path)
    assert isinstance(value, dict)
    return value


def calibration_client(ctx: RunContext) -> ModelClient:
    """Calibration spend goes to its own ledger (still counted against the shared budget)."""
    return make_client(ctx.settings, ledger_path=calibration_dir(ctx.run_dir) / "cost.json")


# --- one attempt -------------------------------------------------------------------------


def solve(ctx: RunContext, client: ModelClient, task_dir: Path, attempt: int) -> tuple[str, bool]:
    """One independent attempt from instruction.md alone: (its patch, whether it submitted).
    An agent that runs out of turns is still graded on what it changed; a budget stop or a
    replay miss is not an attempt and propagates."""
    profile = ctx.profile
    task_id = task_dir.name
    repo = ensure_clone(profile.repo_url, ctx.repo_dir, profile.base_commit)
    tree = checkout_tree(
        repo,
        profile.base_commit,
        ctx.settings.work_dir / "trees" / f"{task_id}-solve-{attempt}",
    )
    label = f"solve:{task_id}:{attempt}"
    tools = [
        *TreeTools(tree, writable=True, write_guard=write_guard(profile)).tools(),
        *ContainerTools(ctx, tree, label).tools(),
    ]
    prompt_vars = ctx.language.prompt_vars()
    try:
        run_agent(
            client,
            SOLVER_ROLE,
            render_prompt("solver_system", **prompt_vars),
            render_prompt(
                "solver",
                repo_url=profile.repo_url,
                base_ref=profile.base_ref,
                attempt=attempt,
                instruction=(task_dir / "instruction.md").read_text(encoding="utf-8"),
            ),
            tools,
            ImplementationSummary,
            max_turns=SOLVER_MAX_TURNS,
            on_submit=lambda _: None if diff_worktree(tree).strip() else EMPTY_CHANGE,
            tags={"stage": "calibrate", "task": task_id, "attempt": str(attempt)},
            submit_description="Submit when your change is complete.",
        )
    except (BudgetExceeded, ReplayMiss):
        raise
    except ModelError:
        return diff_worktree(tree), False
    return diff_worktree(tree), True


def grade_with_harbor(
    task_dir: Path, patch: str, out_dir: Path, extra_ca_file: str | None
) -> dict[str, Any]:
    """Grade a patch through Harbor: a copy of the task whose solution is the patch, run by
    Harbor's oracle agent (which applies it), then the task's own verifier."""
    from taskforge.gates import _harbor_grading, per_test
    from taskforge.validate import CA_NAME, run_agent

    with tempfile.TemporaryDirectory(prefix="tfcalib-") as tmp:
        copy = Path(tmp) / task_dir.name
        shutil.copytree(task_dir, copy, ignore=shutil.ignore_patterns("evidence"))
        (copy / "solution" / "solution.patch").write_text(patch, encoding="utf-8")
        if extra_ca_file:
            shutil.copyfile(extra_ca_file, copy / "environment" / CA_NAME)
        run = run_agent(copy, "oracle", out_dir)
    grading = _harbor_grading(out_dir)
    f2p = grading.get("fail_to_pass", {})
    return {
        "reward": run.reward,
        "exception": run.exception,
        "fail_to_pass_passed": sum(1 for v in f2p.values() if v == "passed"),
        "fail_to_pass_total": len(f2p),
        "pass_to_pass_failed_count": len(grading.get("pass_to_pass_failed", [])),
        "grading": per_test(grading),
    }


def _verifier_log(out_dir: Path, names: tuple[str, ...]) -> str:
    for name in names:
        found = sorted(out_dir.glob(f"*/*/verifier/{name}"))
        if found:
            return found[-1].read_text(encoding="utf-8", errors="replace")
    return ""


def triage(
    ctx: RunContext,
    client: ModelClient,
    task_dir: Path,
    attempt: int,
    patch: str,
    graded: dict[str, Any],
    log: str,
) -> TriageVerdict:
    """Why a failed attempt failed: spec gap, genuinely hard, or agent error."""
    f2p = graded["grading"]["fail_to_pass"]
    failing = sorted(t for t, v in f2p.items() if v != "passed")
    language = ctx.language
    tests = task_test_file(task_dir, ctx.profile).read_text(encoding="utf-8")
    try:
        sources = language.test_sources(tests, {language.test_key(t) for t in failing})
    except SyntaxError:
        sources = ""
    prompt = render_prompt(
        "triage",
        instruction=(task_dir / "instruction.md").read_text(encoding="utf-8"),
        failing=failing,
        total=len(f2p),
        regressions=graded["pass_to_pass_failed_count"],
        fence=language.fence,
        failing_sources=sources[:30_000] or "\n".join(failing),
        patch=patch[:30_000] or "(the agent changed nothing)",
        log=log[-TRIAGE_LOG_CHARS:],
    )
    return client.structured(
        TRIAGE_ROLE,
        render_prompt("triage_system"),
        prompt,
        TriageVerdict,
        tags={"stage": "triage", "task": task_dir.name, "attempt": str(attempt)},
    )


# --- a task and a run --------------------------------------------------------------------


def task_id_of(task_dir: Path) -> str:
    meta = tomllib.loads((task_dir / "task.toml").read_text(encoding="utf-8"))["metadata"]
    return str(meta["task_id"])


def calibrate_task(
    ctx: RunContext,
    client: ModelClient,
    task_dir: Path,
    k: int,
    *,
    log: Callable[[str], None] = print,
) -> dict[str, Any]:
    task_id = task_id_of(task_dir)
    out = calibration_dir(ctx.run_dir) / task_id
    out.mkdir(parents=True, exist_ok=True)
    jobs = ctx.settings.root / "jobs" / "calibration" / ctx.run_id / task_id
    attempts = []
    for attempt in range(1, k + 1):
        record_path = out / f"attempt{attempt}.json"
        if record_path.is_file():  # resume: an attempt is recorded once
            attempts.append(read_json(record_path))
            continue
        log(f"{task_id}: attempt {attempt}/{k}")
        patch, submitted = solve(ctx, client, task_dir, attempt)
        (out / f"attempt{attempt}.patch").write_text(patch, encoding="utf-8")
        job = jobs / f"attempt-{attempt}"
        graded = grade_with_harbor(task_dir, patch, job, ctx.settings.extra_ca_file)
        solved = graded["reward"] == 1.0
        record: dict[str, Any] = {
            "attempt": attempt,
            "solved": solved,
            **{k_: v for k_, v in graded.items() if k_ != "grading"},
            "fail_to_pass_ids": sorted(graded["grading"]["fail_to_pass"]),
            "failing_feature_tests": sorted(
                t for t, v in graded["grading"]["fail_to_pass"].items() if v != "passed"
            ),
            "pass_to_pass_failed": graded["grading"]["pass_to_pass_failed"],
            "patch_lines": len(patch.splitlines()),
            "submitted": submitted,
        }
        if not solved:
            verifier_log = _verifier_log(
                job, ("pytest.log", "vitest.log", "ctest.log", "test-stdout.txt")
            )
            verifier_log = verifier_log[-TRIAGE_LOG_CHARS:]
            (out / f"attempt{attempt}.log").write_text(verifier_log, encoding="utf-8")
            verdict = triage(ctx, client, task_dir, attempt, patch, graded, verifier_log)
            record["triage"] = verdict.model_dump()
        write_json(record_path, record)
        log(
            f"{task_id}: attempt {attempt}: reward {graded['reward']}"
            + (f" ({record['triage']['category']})" if not solved else "")
        )
        attempts.append(record)
    solved_n = sum(1 for a in attempts if a["solved"])
    triage_counts: dict[str, int] = {}
    for a in attempts:
        if "triage" in a:
            cat = a["triage"]["category"]
            triage_counts[cat] = triage_counts.get(cat, 0) + 1
    model, effort = client.model_for(SOLVER_ROLE)
    return {
        "task_id": task_id,
        "solver": {"agent": "taskforge-solver", "model": model, "effort": effort},
        "k": k,
        "solved": solved_n,
        "solve_rate": round(solved_n / k, 4) if k else 0.0,
        "difficulty": difficulty_label(solved_n, k),
        "rewards": [a["reward"] for a in attempts],
        "triage": triage_counts,
    }


def calibrate_run(
    ctx: RunContext,
    task_dirs: list[Path],
    k: int,
    *,
    log: Callable[[str], None] = print,
) -> dict[str, Any]:
    """Calibrate the given task folders of one run and record calibration.json."""
    client = calibration_client(ctx)
    recorded = load_calibration(ctx.run_dir)
    tasks = dict(recorded.get("tasks", {}))
    for task_dir in task_dirs:
        summary = calibrate_task(ctx, client, task_dir, k, log=log)
        tasks[summary["task_id"]] = summary
    data = {"k": k, "tasks": dict(sorted(tasks.items()))}
    write_json(ctx.run_dir / "calibration.json", data)
    return data


def g14_record(entry: dict[str, Any]) -> dict[str, Any]:
    """evidence/G14.json for a calibrated task (diagnostic: never blocks a task)."""
    triage = entry.get("triage", {})
    detail = (
        f"{entry['solved']}/{entry['k']} independent attempts solved it "
        f"({entry['solver']['model']}, {entry['solver']['effort']} effort): {entry['difficulty']}"
    )
    if triage:
        detail += "; failures: " + ", ".join(f"{n} {c}" for c, n in sorted(triage.items()))
    return {
        "data": entry,
        "detail": detail,
        "gate": "G14",
        "passed": entry["solved"] > 0,
        "required": False,
    }
