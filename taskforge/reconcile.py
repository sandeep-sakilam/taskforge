"""Reconciliation: run the hidden tests on the reference patch; when they disagree, a
reviewer decides which side is wrong and that side is regenerated (at most 3 rounds)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal

from pydantic import BaseModel

from taskforge.context import RunContext
from taskforge.hashing import write_json
from taskforge.implementer import implement
from taskforge.intake import load_baseline
from taskforge.languages import Language
from taskforge.prompts import render_prompt
from taskforge.spec import FeatureSpec, render_instruction, save_spec, spec_dir
from taskforge.testrun import run_tests
from taskforge.testwriter import write_tests


class ReconcileError(RuntimeError):
    pass


class Verdict(BaseModel):
    side: Literal["implementation", "tests", "spec"]
    reason: str
    requirement_id: str
    clarified_requirement: str


@dataclass
class Reconciled:
    spec: FeatureSpec
    patch: str
    tests: str
    rounds: list[dict[str, Any]] = field(default_factory=list)


def failing_source(tests: str, test_ids: list[str], language: Language | None = None) -> str:
    """Source of the named tests (plus nothing else); the whole file when it did not load
    (a `<collection>` failure: the log then shows why, e.g. a compiler error)."""
    if any(t.endswith("::<collection>") for t in test_ids):
        return tests
    if language is None:
        from taskforge.languages.python import PythonLanguage

        language = PythonLanguage()
    return language.test_sources(tests, {language.test_key(t) for t in test_ids})


def check_against_patch(
    ctx: RunContext, spec: FeatureSpec, patch: str, tests: str, label: str
) -> tuple[list[str], list[str], str]:
    """Run the whole suite plus the feature tests with the patch applied.
    Returns (failing feature tests, failing regression tests, log tail)."""
    profile = ctx.profile
    feature = profile.test.feature_test_file
    run = run_tests(
        ctx.executor,
        profile,
        ctx.env_image,
        patches=[patch],
        test_files={feature: tests},
        targets=profile.run_targets,
        label=label,
    )
    regression = load_baseline(ctx.run_dir)["regression"]
    feature_ids = [t for t in run.results if t.startswith(feature + "::")]
    bad_feature = sorted(t for t in feature_ids if run.results[t] != "passed")
    if not feature_ids:
        bad_feature = [f"{feature}::<collection>"]
    bad_regression = sorted(t for t in regression if run.results.get(t) != "passed")
    return bad_feature, bad_regression, run.log


def reconcile(
    ctx: RunContext,
    spec: FeatureSpec,
    patch: str,
    tests: str,
    *,
    impl_attempt: int = 1,
    test_attempt: int = 1,
    max_rounds: int = 3,
) -> Reconciled:
    state = Reconciled(spec, patch, tests)
    out = spec_dir(ctx.run_dir, spec.id)
    spec_version = 1
    for round_no in range(1, max_rounds + 2):
        bad_feature, bad_regression, log = check_against_patch(
            ctx, state.spec, state.patch, state.tests, f"reconcile:{spec.id}:{round_no}"
        )
        entry: dict[str, Any] = {
            "round": round_no,
            "failing_feature_tests": bad_feature,
            "failing_regression_tests": bad_regression[:50],
        }
        state.rounds.append(entry)
        write_json(out / "reconcile.json", {"rounds": state.rounds})
        if not bad_feature and not bad_regression:
            entry["result"] = "agreed"
            write_json(out / "reconcile.json", {"rounds": state.rounds, "agreed": True})
            return state
        if round_no > max_rounds:
            break
        if bad_regression:
            verdict = Verdict(
                side="implementation",
                reason=(
                    "The change breaks existing tests that must keep passing: "
                    + ", ".join(bad_regression[:10])
                    + "\nTest output tail:\n"
                    + log[-6000:]
                ),
                requirement_id="",
                clarified_requirement="",
            )
        else:
            verdict = ctx.models.structured(
                "reviewer",
                render_prompt("reviewer_system", repo_url=ctx.profile.repo_url),
                render_prompt(
                    "reviewer",
                    instruction=render_instruction(state.spec),
                    failing_source=failing_source(state.tests, bad_feature, ctx.language),
                    log=log[-12000:],
                    patch=state.patch,
                    fence=ctx.language.fence,
                ),
                Verdict,
                tags={"stage": "reconcile", "task": spec.id, "round": str(round_no)},
            )
        entry["verdict"] = verdict.model_dump()
        write_json(out / "reconcile.json", {"rounds": state.rounds})
        if verdict.side == "spec":
            original = out / "spec.v1.json"
            if not original.is_file():
                write_json(original, state.spec.model_dump())
            reqs = [
                r.model_copy(update={"text": verdict.clarified_requirement})
                if r.id == verdict.requirement_id and verdict.clarified_requirement
                else r
                for r in state.spec.requirements
            ]
            spec_version += 1
            state.spec = state.spec.model_copy(update={"requirements": reqs})
            save_spec(ctx.run_dir, state.spec, version=spec_version)
            note = f"The specification was clarified ({verdict.requirement_id}): {verdict.reason}"
            impl_attempt += 1
            state.patch = implement(ctx, state.spec, impl_attempt, note, state.patch)
            test_attempt += 1
            state.tests = write_tests(ctx, state.spec, test_attempt, note, state.tests)
        elif verdict.side == "implementation":
            impl_attempt += 1
            state.patch = implement(ctx, state.spec, impl_attempt, verdict.reason, state.patch)
        else:
            test_attempt += 1
            state.tests = write_tests(ctx, state.spec, test_attempt, verdict.reason, state.tests)
    write_json(out / "reconcile.json", {"rounds": state.rounds, "agreed": False})
    raise ReconcileError(
        f"{spec.id}: implementation and tests still disagree after {max_rounds} rounds"
    )
