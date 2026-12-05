"""G10-G13 on the packaged fixture task (G9 needs a model and is covered live)."""

from pathlib import Path

import pytest

from taskforge.adversarial import gate_leak, gate_scope, gate_traceability, gate_upstream
from taskforge.capability_map import build_capability_map
from taskforge.config import Settings
from taskforge.context import RunContext
from taskforge.hashing import write_json
from taskforge.package import assemble_inputs, write_task
from taskforge.profile import load_profile
from tests.fixture_task import make_fixture_run


@pytest.mark.docker
def test_g10_to_g13_on_fixture(tmp_path: Path, e2e_settings: Settings) -> None:
    profile_path, run_dir, repo = make_fixture_run(tmp_path)
    profile = load_profile(profile_path)
    ctx = RunContext.create(profile_path, run_dir.name, e2e_settings, "live")
    build_capability_map(ctx, with_coverage=False)
    # "Upstream" is the base commit itself: the feature is absent there.
    write_json(run_dir / "upstream.json", {"branch": "main", "commit": profile.base_commit})
    task_dir = run_dir / "packages" / "shout-helper"
    write_task(profile, assemble_inputs(run_dir, profile, "shout-helper"), task_dir, repo)
    g10 = gate_traceability(ctx, task_dir, "shout-helper")
    assert g10.passed, g10.detail
    assert g10.data["coverage"] == {
        "R1": ["test_shout_basic"],
        "R2": ["test_shout_marks"],
        "R3": ["test_shout_negative"],
    }
    assert gate_leak(ctx, task_dir, "shout-helper").passed
    g13 = gate_scope(ctx, task_dir, "shout-helper")
    assert g13.passed, g13.detail
    g12 = gate_upstream(ctx, task_dir, "shout-helper")
    assert g12.passed and g12.data["passing"] == []
