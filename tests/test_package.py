import json
import os
import tomllib
from pathlib import Path

from click.testing import CliRunner

from taskforge.cli import cli
from taskforge.package import assemble_inputs, latest_attempt, write_task
from taskforge.profile import load_profile
from taskforge.reproduce import compare_trees, reproduce_task
from taskforge.validate import find_tasks, format_table, harbor_command, read_trial
from tests.fixture_task import make_fixture_run


def _package(root: Path) -> tuple[Path, Path]:
    profile_path, run_dir, repo = make_fixture_run(root)
    profile = load_profile(profile_path)
    dest = root / "tasks" / "minirepo-1.0.0" / "shout-helper"
    write_task(profile, assemble_inputs(run_dir, profile, "shout-helper"), dest, repo)
    return dest, run_dir


def test_latest_attempt(tmp_path: Path) -> None:
    for n in (1, 2, 10):
        (tmp_path / f"solution.attempt{n}.patch").write_text(str(n))
    (tmp_path / "solution.attemptx.patch").write_text("x")
    assert latest_attempt(tmp_path, "solution", ".patch").read_text() == "10"


def test_package_layout_and_contents(tmp_path: Path) -> None:
    dest, _ = _package(tmp_path)
    files = sorted(p.relative_to(dest).as_posix() for p in dest.rglob("*") if p.is_file())
    assert files == [
        "environment/Dockerfile",
        "environment/repo.bundle",
        "instruction.md",
        "solution/solution.patch",
        "solution/solve.sh",
        "task.toml",
        "tests/fail_to_pass.json",
        "tests/grade.py",
        "tests/pass_to_pass.json",
        "tests/test.sh",
        "tests/test_feature.py",
    ]
    assert (dest / "evidence").is_dir()
    assert os.access(dest / "solution" / "solve.sh", os.X_OK)
    assert os.access(dest / "tests" / "test.sh", os.X_OK)
    toml = tomllib.loads((dest / "task.toml").read_text())
    assert toml["task"]["name"] == "taskforge/minirepo-shout-helper"
    assert toml["verifier"]["environment_mode"] == "shared"
    meta = toml["metadata"]
    assert meta["profile"] == "minirepo" and meta["task_id"] == "shout-helper"
    assert len(meta["base_commit"]) == 40
    assert meta["feature_tests"] == 3 and meta["regression_tests"] == 12
    # The latest patch attempt is shipped, and the Dockerfile copies nothing from tests/solution.
    assert "def shout" in (dest / "solution" / "solution.patch").read_text()
    dockerfile = (dest / "environment" / "Dockerfile").read_text()
    assert "solution" not in dockerfile.replace("Nothing from solution/", "")
    assert "/solution/solution.patch" in (dest / "solution" / "solve.sh").read_text()
    f2p = json.loads((dest / "tests" / "fail_to_pass.json").read_text())
    assert f2p == sorted(f2p) and all("test_taskforge_feature.py::" in t for t in f2p)
    assert "def shout" not in (dest / "instruction.md").read_text()


def test_feature_tests_passing_at_base_become_pass_to_pass(tmp_path: Path) -> None:
    profile_path, run_dir, _ = make_fixture_run(tmp_path)
    record = run_dir / "tasks" / "shout-helper" / "testwriter.attempt1.json"
    data = json.loads(record.read_text())
    key = "tests/test_taskforge_feature.py::test_shout_negative"
    data["base_runs"][-1][key] = "passed"
    record.write_text(json.dumps(data))
    inputs = assemble_inputs(run_dir, load_profile(profile_path), "shout-helper")
    assert key not in inputs.fail_to_pass and key in inputs.pass_to_pass
    assert len(inputs.fail_to_pass) == 2


def test_repackaging_is_byte_identical_and_reproduce_passes(tmp_path: Path) -> None:
    dest, _ = _package(tmp_path)
    (dest / "evidence" / "g2.json").write_text("{}")
    assert reproduce_task(dest, tmp_path).ok
    # Evidence survives a rewrite; a hand edit is caught.
    _package(tmp_path)
    assert (dest / "evidence" / "g2.json").exists()
    (dest / "instruction.md").write_text("hand edited\n")
    assert reproduce_task(dest, tmp_path).differences == ["differs: instruction.md"]


def test_compare_trees_reports_missing_and_extra(tmp_path: Path) -> None:
    a, b = tmp_path / "a", tmp_path / "b"
    for d in (a, b):
        (d / "evidence").mkdir(parents=True)
    (a / "x").write_text("1")
    (b / "y").write_text("1")
    (b / "evidence" / "log").write_text("ignored")
    (b / "ca.crt").write_text("ignored")
    assert compare_trees(a, b) == ["missing: x", "extra: y"]


def test_find_tasks_and_harbor_command(tmp_path: Path) -> None:
    dest, _ = _package(tmp_path)
    assert find_tasks(tmp_path / "tasks") == [dest]
    assert find_tasks(dest) == [dest]
    cmd = harbor_command(dest, "nop", tmp_path / "out")
    assert cmd[1:] == [
        "run",
        "-p",
        str(dest),
        "-a",
        "nop",
        "-k",
        "1",
        "-o",
        str(tmp_path / "out"),
        "--no-delete",
        "-y",
    ]


def test_read_trial(tmp_path: Path) -> None:
    trial = tmp_path / "2026-12-05__10-00-00" / "task__abc"
    trial.mkdir(parents=True)
    (trial.parent / "result.json").write_text("{}")
    (trial / "result.json").write_text(
        json.dumps({"verifier_result": {"rewards": {"reward": 1.0}}, "exception_info": None})
    )
    assert read_trial(tmp_path) == (1.0, None)
    assert read_trial(tmp_path / "missing")[0] is None


def test_format_table() -> None:
    from taskforge.validate import AgentRun, TaskResult

    res = TaskResult(Path("tasks/click-8.5.1/demo"))
    res.runs = [
        AgentRun("nop", 0.0, None, Path("."), 0),
        AgentRun("oracle", 1.0, None, Path("."), 0),
    ]
    table = format_table([res])
    assert "click-8.5.1/demo" in table and "PASS" in table
    res.runs[1] = AgentRun("oracle", 0.5, None, Path("."), 0)
    assert "FAIL" in format_table([res])


def test_cli_validate_and_reproduce_with_no_tasks(tmp_path: Path) -> None:
    runner = CliRunner()
    empty = tmp_path / "tasks"
    empty.mkdir()
    assert "nothing to validate" in runner.invoke(cli, ["validate", str(empty)]).output
    assert "nothing to reproduce" in runner.invoke(cli, ["reproduce", str(empty)]).output
