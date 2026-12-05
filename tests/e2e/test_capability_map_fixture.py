from pathlib import Path

import pytest

from taskforge.capability_map import build_capability_map
from taskforge.config import Settings
from taskforge.context import RunContext
from tests.fixture_repo import make_fixture_profile


@pytest.mark.docker
def test_capability_map_with_coverage(tmp_path: Path, e2e_settings: Settings) -> None:
    profile, _repo, _commit = make_fixture_profile(tmp_path)
    ctx = RunContext.create(profile, "e2e", e2e_settings, exec_mode="live")
    cmap = build_capability_map(ctx)
    tests = cmap["tests"]
    assert tests["source_to_tests"]["src/minirepo/units.py"][0] == "tests/test_units.py"
    assert "src/minirepo/text.py" in tests["test_to_sources"]["tests/test_text.py"]
    assert (ctx.run_dir / "capability_map" / "map.md").is_file()
