"""The organisers' nop and oracle Harbor commands on a packaged fixture task."""

import json
from pathlib import Path

import pytest

from taskforge.config import Settings
from taskforge.package import assemble_inputs, write_task
from taskforge.profile import load_profile
from taskforge.validate import validate_task
from tests.fixture_task import make_fixture_run


@pytest.mark.docker
def test_fixture_task_nop_zero_oracle_one(tmp_path: Path, e2e_settings: Settings) -> None:
    profile_path, run_dir, repo = make_fixture_run(tmp_path)
    profile = load_profile(profile_path)
    dest = tmp_path / "tasks" / "minirepo-1.0.0" / "shout-helper"
    write_task(profile, assemble_inputs(run_dir, profile, "shout-helper"), dest, repo)
    result = validate_task(dest, tmp_path / "jobs", e2e_settings.extra_ca_file)
    by_agent = {r.agent: r for r in result.runs}
    assert by_agent["nop"].exception is None and by_agent["nop"].reward == 0.0
    assert by_agent["oracle"].exception is None and by_agent["oracle"].reward == 1.0
    assert result.ok
    # The grader's details are kept next to the reward.
    grading = sorted((tmp_path / "jobs").rglob("verifier/grading.json"))
    assert len(grading) == 2
    details = [json.loads(p.read_text()) for p in grading]
    assert sorted(d["reward"] for d in details) == [0.0, 1.0]
    assert not (dest / "environment" / "extra-ca.crt").exists()
