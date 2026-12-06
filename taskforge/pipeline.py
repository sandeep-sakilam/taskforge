"""`taskforge run`: every stage in order, resumable. Each stage writes under runs/<run-id>/
and is skipped when its output already exists, so a run can be resumed or replayed."""

from __future__ import annotations

import shutil
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from taskforge.context import RunContext
from taskforge.gates import GateResult, run_core_gates
from taskforge.hashing import read_json, write_json
from taskforge.ideation import Candidate, load_selection, run_ideation
from taskforge.implementer import GuardRailError, implement
from taskforge.models.base import BudgetExceeded
from taskforge.package import (
    assemble_inputs,
    latest_attempt,
    task_slug,
    tasks_root,
    write_task,
)
from taskforge.reconcile import ReconcileError, reconcile
from taskforge.spec import load_spec, spec_dir, write_spec
from taskforge.testwriter import write_tests

# Extra gate stages (F11, F12) register here: fn(ctx, task_dir, spec_id) -> list[GateResult].
GateStage = Callable[[RunContext, Path, str], list[GateResult]]


def mutation_stage(ctx: RunContext, task_dir: Path, task_id: str) -> list[GateResult]:
    from taskforge.gates import save_gate
    from taskforge.mutation import run_mutation

    return [save_gate(task_dir, run_mutation(ctx, task_dir, task_id))]


def adversarial_gates(ctx: RunContext, task_dir: Path, task_id: str) -> list[GateResult]:
    from taskforge.adversarial import adversarial_stage

    return adversarial_stage(ctx, task_dir, task_id)


EXTRA_GATES: list[GateStage] = [mutation_stage, adversarial_gates]

Log = Callable[[str], None]


def _attempt_number(folder: Path, stem: str, suffix: str) -> int:
    try:
        path = latest_attempt(folder, stem, suffix)
    except FileNotFoundError:
        return 0
    return int(path.name[len(stem) + len(".attempt") : -len(suffix)])


def status_path(ctx: RunContext, task_id: str) -> Path:
    return spec_dir(ctx.run_dir, task_id) / "status.json"


def load_status(ctx: RunContext, task_id: str) -> dict[str, Any] | None:
    path = status_path(ctx, task_id)
    if not path.is_file():
        return None
    value = read_json(path)
    assert isinstance(value, dict)
    return value


def ensure_foundation(ctx: RunContext, log: Log, candidates: int = 16) -> dict[str, Any]:
    """Intake, capability map and ideation (each skipped when already recorded)."""
    from taskforge.capability_map import build_capability_map
    from taskforge.intake import run_intake

    if not (ctx.run_dir / "intake" / "baseline.json").is_file():
        log("intake: running the suite at the base commit")
        run_intake(ctx)
    if not (ctx.run_dir / "capability_map" / "map.json").is_file():
        log("capability map: building")
        build_capability_map(ctx)
    if not (ctx.run_dir / "ideation" / "selection.json").is_file():
        log("ideation: generating and selecting candidates")
        run_ideation(ctx, count=candidates)
    return load_selection(ctx.run_dir)


def package_dir(ctx: RunContext, task_id: str) -> Path:
    return ctx.run_dir / "packages" / task_slug(task_id)


def build_task(ctx: RunContext, card: Candidate, log: Log) -> Path:
    """Spec, implementation, hidden tests, reconciliation and packaging for one card."""
    folder = spec_dir(ctx.run_dir, card.id)
    if (folder / "spec.json").is_file():
        spec = load_spec(ctx.run_dir, card.id)
    else:
        log(f"{card.id}: writing the spec")
        spec = write_spec(ctx, card)
    impl_n = _attempt_number(folder, "solution", ".patch")
    if impl_n == 0:
        log(f"{card.id}: implementing")
        implement(ctx, spec, 1)
        impl_n = 1
    suffix = ctx.profile.feature_suffix
    test_n = _attempt_number(folder, "test_feature", suffix)
    if test_n == 0:
        log(f"{card.id}: writing hidden tests")
        write_tests(ctx, spec, 1)
        test_n = 1
    patch = (folder / f"solution.attempt{impl_n}.patch").read_text(encoding="utf-8")
    tests = (folder / f"test_feature.attempt{test_n}{suffix}").read_text(encoding="utf-8")
    log(f"{card.id}: reconciling")
    reconcile(ctx, spec, patch, tests, impl_attempt=impl_n, test_attempt=test_n)
    dest = package_dir(ctx, card.id)
    repo_dir = ctx.repo_dir if ctx.profile.repo_url.startswith("file://") else None
    write_task(ctx.profile, assemble_inputs(ctx.run_dir, ctx.profile, card.id), dest, repo_dir)
    return dest


# Latest Harbor results (G2-G4) of a task, kept with its committed run record.
HARBOR_RECORD = "harbor.json"


def run_gates(ctx: RunContext, task_dir: Path, task_id: str, harbor: bool) -> list[GateResult]:
    record = spec_dir(ctx.recorded_run or ctx.run_dir, task_id) / HARBOR_RECORD
    results = run_core_gates(ctx, task_dir, harbor=harbor, harbor_record=record)
    for stage in EXTRA_GATES:
        results += stage(ctx, task_dir, task_id)
    return results


def gate_feedback(failed: list[GateResult]) -> tuple[str, str]:
    """Which side goes back (implementation or tests) and the reason, from failed gates."""
    names = {g.gate for g in failed}
    text = "\n".join(f"{g.gate}: {g.detail}" for g in failed)
    if "G12" in names:
        return "reject", "the feature already exists upstream:\n" + text
    if names & {"G13"} and not names & {"G2", "G4", "G5", "G6", "G8", "G9", "G10", "G11"}:
        return "implementation", "The reference implementation failed validation checks:\n" + text
    if names & {"G2", "G4", "G5", "G6", "G8", "G9", "G10", "G11"}:
        return "tests", "The hidden tests failed validation checks:\n" + text
    return "implementation", "The reference implementation failed validation checks:\n" + text


def process_task(ctx: RunContext, card: Candidate, log: Log, harbor: bool = True) -> dict[str, Any]:
    """Build and validate one task; a failed required gate sends the task back once."""
    status = load_status(ctx, card.id)
    if status and status["state"] in ("accepted", "rejected"):
        return status
    started = time.time()
    status = {"task_id": card.id, "family": card.family, "state": "in-progress", "history": []}
    try:
        task_dir = build_task(ctx, card, log)
        for round_no in (1, 2):
            log(f"{card.id}: gauntlet round {round_no}")
            results = run_gates(ctx, task_dir, card.id, harbor)
            failed = [g for g in results if g.required and not g.passed]
            status["history"].append(
                {"round": round_no, "gates": {g.gate: g.passed for g in results}}
            )
            if not failed:
                status["state"] = "accepted"
                break
            side, reason = gate_feedback(failed)
            if round_no == 2 or side == "reject":
                status["state"] = "rejected"
                status["reason"] = "; ".join(f"{g.gate}: {g.detail}" for g in failed)
                break
            log(f"{card.id}: {', '.join(g.gate for g in failed)} failed; back to the {side}")
            folder = spec_dir(ctx.run_dir, card.id)
            spec = load_spec(ctx.run_dir, card.id)
            if side == "tests":
                suffix = ctx.profile.feature_suffix
                n = _attempt_number(folder, "test_feature", suffix)
                prev = (folder / f"test_feature.attempt{n}{suffix}").read_text(encoding="utf-8")
                write_tests(ctx, spec, n + 1, reason, prev)
            else:
                n = _attempt_number(folder, "solution", ".patch")
                prev = (folder / f"solution.attempt{n}.patch").read_text(encoding="utf-8")
                implement(ctx, spec, n + 1, reason, prev)
            task_dir = build_task(ctx, card, log)
    except (ReconcileError, GuardRailError) as exc:
        status["state"] = "rejected"
        status["reason"] = str(exc)
    except BudgetExceeded:
        raise
    status["seconds"] = round(time.time() - started, 1)
    write_json(status_path(ctx, card.id), status)
    log(
        f"{card.id}: {status['state']}"
        + (f" ({status.get('reason')})" if status.get("reason") else "")
    )
    return status


def next_card(selection: dict[str, Any], queue: list[str], families_taken: set[str]) -> str | None:
    """The next candidate to try: selected ones first, then reserves in a free family."""
    for task_id in list(queue):
        family = selection["cards"][task_id]["family"]
        if family not in families_taken:
            queue.remove(task_id)
            return task_id
    return queue.pop(0) if queue else None


def run_pipeline(
    ctx: RunContext,
    count: int = 5,
    *,
    harbor: bool = True,
    candidates: int = 16,
    log: Log = print,
) -> dict[str, Any]:
    from taskforge.report import write_manifest

    write_manifest(ctx)
    selection = ensure_foundation(ctx, log, candidates)
    queue = [*selection["selected"], *selection["reserves"]]
    accepted: list[str] = []
    rejected: list[str] = []
    while len(accepted) < count:
        families = {selection["cards"][t]["family"] for t in accepted}
        task_id = next_card(selection, queue, families)
        if task_id is None:
            log("no candidates left")
            break
        card = Candidate.model_validate(selection["cards"][task_id])
        status = process_task(ctx, card, log, harbor)
        (accepted if status["state"] == "accepted" else rejected).append(task_id)
    summary = {
        "accepted": accepted,
        "rejected": rejected,
        "count": count,
        "candidates": candidates,
    }
    write_json(ctx.run_dir / "pipeline.json", summary)
    write_manifest(ctx)
    return summary


def publish(ctx: RunContext, task_ids: list[str]) -> list[Path]:
    """Copy accepted task folders (with evidence) to tasks/<repo>-<tag>/<slug>."""
    root = tasks_root(ctx.profile, ctx.root)
    out = []
    for task_id in task_ids:
        src, dest = package_dir(ctx, task_id), root / task_slug(task_id)
        if dest.exists():
            shutil.rmtree(dest)
        shutil.copytree(src, dest, ignore=shutil.ignore_patterns("*.crt"))
        out.append(dest)
    return out
