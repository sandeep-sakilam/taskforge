"""G1-G7 on the packaged fixture task, with real Harbor runs for G2-G4."""

from pathlib import Path

import pytest

from taskforge.config import Settings
from taskforge.context import RunContext
from taskforge.gates import gate_tamper, run_core_gates
from taskforge.package import assemble_inputs, write_task
from taskforge.profile import load_profile
from tests.fixture_task import make_fixture_run


@pytest.mark.docker
def test_core_gates_on_fixture_task(tmp_path: Path, e2e_settings: Settings) -> None:
    profile_path, run_dir, repo = make_fixture_run(tmp_path)
    profile = load_profile(profile_path)
    ctx = RunContext.create(profile_path, run_dir.name, e2e_settings, "live")
    task_dir = run_dir / "packages" / "shout-helper"
    write_task(profile, assemble_inputs(run_dir, profile, "shout-helper"), task_dir, repo)
    results = {g.gate: g for g in run_core_gates(ctx, task_dir, jobs_root=tmp_path / "jobs")}
    assert {g: r.passed for g, r in results.items()} == {f"G{i}": True for i in range(1, 8)}
    assert (task_dir / "evidence" / "G4.json").is_file()
    # Replaying without Harbor reads G2-G4 back from evidence.
    again = {g.gate: g.passed for g in run_core_gates(ctx, task_dir, harbor=False)}
    assert all(again.values())
    # The tamper attempt (stub tests, emptied test file, pass-everything conftest) scores 0.0.
    assert gate_tamper(ctx, task_dir).detail.endswith(": 0.0")
