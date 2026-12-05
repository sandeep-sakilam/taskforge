import inspect
from pathlib import Path

from taskforge.capability_map import build_capability_map
from taskforge.config import load_settings
from taskforge.context import RunContext
from taskforge.testwriter import (
    build_context,
    function_of,
    requirement_tags,
    static_problems,
)
from tests.fixture_repo import make_fixture_profile
from tests.test_spec import make_spec

GOOD = '''
import minirepo


def test_basic():
    """Requirements: R1, R2. Shouts."""
    assert minirepo.shout("hi") == "HI!"


def test_negative():
    """Requirements: R3."""
    import pytest
    with pytest.raises(ValueError):
        minirepo.shout("x", marks=-1)
'''


def test_requirement_tags() -> None:
    assert requirement_tags(GOOD) == {"test_basic": ["R1", "R2"], "test_negative": ["R3"]}


def test_static_problems_ok_and_bad() -> None:
    assert static_problems(GOOD, ["R1", "R2", "R3"]) == []
    problems = static_problems(GOOD, ["R1", "R2", "R3", "R4"])
    assert any("R4" in p for p in problems)
    bad = GOOD.replace('"""Requirements: R3."""', '"""Checks negatives."""')
    assert any("docstring must start" in p for p in static_problems(bad, ["R1", "R2"]))
    skip = GOOD + "\n@pytest.mark.skip\ndef test_s():\n    '''Requirements: R1.'''\n"
    assert any("skip" in p for p in static_problems(skip, ["R1", "R2", "R3"]))
    custom = GOOD + "\n@pytest.mark.slow\ndef test_s():\n    '''Requirements: R1.'''\n"
    assert any("parametrize" in p for p in static_problems(custom, ["R1", "R2", "R3"]))
    assert static_problems("def (", ["R1"])[0].startswith("syntax error")


def test_function_of() -> None:
    assert function_of("tests/t.py::TestA::test_b[x-1]") == "test_b"
    assert function_of("tests/t.py::test_c") == "test_c"


def test_test_writer_cannot_reach_the_implementation(tmp_path: Path) -> None:
    """The test writer's context builder has no input for, and no path to, the patch."""
    params = list(inspect.signature(build_context).parameters)
    assert params == ["ctx", "spec", "feedback"]

    profile, _repo, _commit = make_fixture_profile(tmp_path)
    settings = load_settings(root=tmp_path, backend="mock")
    ctx = RunContext.create(profile, "blind", settings, exec_mode="replay")
    build_capability_map(ctx, with_coverage=False)
    spec = make_spec()
    marker = "SECRET_IMPLEMENTATION_MARKER_42"
    task_dir = ctx.run_dir / "tasks" / spec.id
    task_dir.mkdir(parents=True, exist_ok=True)
    (task_dir / "solution.attempt1.patch").write_text(f"+def shout():  # {marker}\n")
    impl_tree = settings.work_dir / "trees" / f"{spec.id}-impl"
    impl_tree.mkdir(parents=True)
    (impl_tree / "impl.py").write_text(marker)

    system, task, tools, _state = build_context(ctx, spec)
    assert marker not in system and marker not in task
    by_name = {t.name: t for t in tools}
    assert "run_tests" not in by_name and "run_python" not in by_name
    assert by_name["search"].handler({"pattern": marker}) == "no matches"
    listing = by_name["list_dir"].handler({"path": "."})
    assert "impl.py" not in listing


def test_render_test_sh() -> None:
    from taskforge.profile import load_profile
    from taskforge.testwriter import render_test_sh

    root = Path(__file__).resolve().parent.parent
    text = render_test_sh(load_profile(root / "profiles" / "click.yaml"))
    assert text.startswith("#!/bin/bash")
    assert "BASE_COMMIT=cf19179e8e2fd54c601378cec9e0d21bb12b6fb1" in text
    assert 'git checkout -q "$BASE_COMMIT" -- tests' in text
    assert "git clean -fdqx -- tests" in text
    assert "cp /tests/test_feature.py tests/test_taskforge_feature.py" in text
    assert "-p no:cacheprovider" in text and "PYTEST_DISABLE_PLUGIN_AUTOLOAD=1" in text
    assert "filterwarnings =\n    error" in text
    assert text.rstrip().endswith("exit 0")
    assert text.index('echo 0.0 > "$LOGS/reward.txt"') < text.index("python3 /tests/grade.py")
