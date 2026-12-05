from pathlib import Path

import pytest

from taskforge.config import Settings
from taskforge.context import RunContext
from taskforge.intake import run_intake
from tests.fixture_repo import make_fixture_profile


@pytest.mark.docker
def test_intake_on_fixture_repo(tmp_path: Path, e2e_settings: Settings) -> None:
    profile, _repo, commit = make_fixture_profile(tmp_path)
    ctx = RunContext.create(profile, "e2e", e2e_settings, exec_mode="live")
    record = run_intake(ctx)
    assert record["base_commit"] == commit
    assert record["regression_count"] == 12
    assert "tests/test_units.py::TestErrors::test_not_a_number" in record["regression"]
    assert "tests/test_units.py::test_parse_size[4k-4096]" in record["regression"]
    assert record["flaky"] == {}
