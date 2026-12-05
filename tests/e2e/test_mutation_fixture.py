"""G8 on the packaged fixture task: mutants run in the task image."""

from pathlib import Path

import pytest

from taskforge.config import Settings
from taskforge.context import RunContext
from taskforge.mutation import run_mutation
from taskforge.package import assemble_inputs, write_task
from taskforge.profile import load_profile
from tests.fixture_task import make_fixture_run


@pytest.mark.docker
def test_mutation_gate_on_fixture(tmp_path: Path, e2e_settings: Settings) -> None:
    profile_path, run_dir, repo = make_fixture_run(tmp_path)
    profile = load_profile(profile_path)
    ctx = RunContext.create(profile_path, run_dir.name, e2e_settings, "live")
    task_dir = run_dir / "packages" / "shout-helper"
    write_task(profile, assemble_inputs(run_dir, profile, "shout-helper"), task_dir, repo)
    result = run_mutation(ctx, task_dir, "shout-helper")
    data = result.data
    assert data["total"] >= 5 and 0 < data["killed"] <= data["total"]
    by_op = {m["operator"]: m for m in data["mutants"]}
    # Dropping the ValueError is caught by test_shout_negative.
    assert by_op["drop-raise"]["killed"]
    assert "test_shout_negative" in " ".join(by_op["drop-raise"]["failing_tests"])
    # `marks < 0` -> `marks <= 0` is not caught (no test uses marks=0): reported as a hint.
    assert not result.passed or data["score"] >= 0.8
    if data["killed"] < data["total"]:
        assert "Surviving mutants" in result.detail
