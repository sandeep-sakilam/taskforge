"""Intake: clone at the base commit, build the environment, baseline the test suite.

The suite runs `test.baseline_runs` times (3 for click). Tests that pass every time form the
regression set (pass-to-pass candidates). Tests whose outcome changes between runs are flaky
and excluded with the reason logged. A test that fails on every run means the base commit is
broken, and intake stops with a clear error.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from taskforge.context import RunContext
from taskforge.hashing import read_json, write_json
from taskforge.repo import ensure_clone, git
from taskforge.testrun import run_tests


class IntakeError(RuntimeError):
    pass


def classify_runs(runs: list[dict[str, str]]) -> dict[str, Any]:
    """Split test ids into regression / flaky / consistently skipped / consistently failing."""
    all_ids = sorted(set().union(*[set(r) for r in runs])) if runs else []
    regression: list[str] = []
    flaky: dict[str, list[str]] = {}
    skipped: list[str] = []
    failing: dict[str, str] = {}
    for test_id in all_ids:
        outcomes = [r.get(test_id, "missing") for r in runs]
        if len(set(outcomes)) > 1:
            flaky[test_id] = outcomes
        elif outcomes[0] == "passed":
            regression.append(test_id)
        elif outcomes[0] == "skipped":
            skipped.append(test_id)
        else:
            failing[test_id] = outcomes[0]
    return {"regression": regression, "flaky": flaky, "skipped": skipped, "failing": failing}


def run_intake(ctx: RunContext) -> dict[str, Any]:
    profile = ctx.profile
    out_dir = ctx.stage_dir("intake")
    repo = ensure_clone(profile.repo_url, ctx.repo_dir, profile.base_commit)
    resolved = git(repo, "rev-parse", f"{profile.base_commit}^{{commit}}").strip()
    if resolved != profile.base_commit:
        raise IntakeError(f"base commit resolves to {resolved}, expected {profile.base_commit}")
    runs: list[dict[str, str]] = []
    summaries: list[dict[str, Any]] = []
    for i in range(profile.test.baseline_runs):
        run = run_tests(ctx.executor, profile, ctx.env_image, label=f"intake-{i + 1}", repeat=i)
        if not run.results:
            raise IntakeError(
                f"baseline run {i + 1} produced no test results; log tail:\n{run.log[-3000:]}"
            )
        runs.append(run.results)
        counts: dict[str, int] = {}
        for outcome in run.results.values():
            counts[outcome] = counts.get(outcome, 0) + 1
        summaries.append(
            {"run": i + 1, "counts": dict(sorted(counts.items())), "exec_key": run.exec_result.key}
        )
    classes = classify_runs(runs)
    record = {
        "profile": profile.name,
        "repo_url": profile.repo_url,
        "base_ref": profile.base_ref,
        "base_commit": profile.base_commit,
        "image": ctx.env_image,
        "runs": summaries,
        "regression_count": len(classes["regression"]),
        "flaky": classes["flaky"],
        "flaky_reason": "outcome changed between baseline runs; excluded from the regression set",
        "skipped": classes["skipped"],
        "failing": classes["failing"],
        "regression": classes["regression"],
    }
    write_json(out_dir / "baseline.json", record)
    (out_dir / "Dockerfile").write_text(ctx.env_dockerfile, encoding="utf-8")
    if classes["failing"]:
        sample = ", ".join(list(classes["failing"])[:5])
        raise IntakeError(
            f"the test suite fails at the base commit ({len(classes['failing'])} tests, "
            f"e.g. {sample}); pick another commit or fix the profile"
        )
    return record


def load_baseline(run_dir: Path) -> dict[str, Any]:
    path = run_dir / "intake" / "baseline.json"
    if not path.is_file():
        raise IntakeError(f"no intake record at {path}; run `taskforge intake` first")
    value = read_json(path)
    assert isinstance(value, dict)
    return value
