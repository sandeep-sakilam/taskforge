"""Difficulty calibration (G14): labels, the recorded summary and how packaging uses it."""

from __future__ import annotations

import tomllib
from pathlib import Path

import pytest

from taskforge.calibration import difficulty_label, g14_record, load_calibration
from taskforge.hashing import read_json, write_json
from taskforge.models.client import DEFAULT_ROLES
from taskforge.package import assemble_inputs, write_task
from taskforge.profile import load_profile
from taskforge.reproduce import reproduce_task
from tests.fixture_task import make_fixture_run

ENTRY = {
    "task_id": "shout-helper",
    "solver": {"agent": "taskforge-solver", "model": "claude-sonnet-5-5", "effort": "medium"},
    "k": 3,
    "solved": 2,
    "solve_rate": 0.6667,
    "difficulty": "medium",
    "rewards": [1.0, 0.5, 1.0],
    "triage": {"spec_gap": 1},
}


@pytest.mark.parametrize(
    ("solved", "k", "label"),
    [
        (3, 3, "easy"),
        (2, 3, "medium"),
        (1, 3, "hard"),
        (0, 3, "very hard"),
        (0, 0, "not yet calibrated"),
    ],
)
def test_difficulty_label(solved: int, k: int, label: str) -> None:
    assert difficulty_label(solved, k) == label


def test_g14_is_diagnostic() -> None:
    record = g14_record(ENTRY)
    assert record["gate"] == "G14"
    assert record["required"] is False
    assert record["passed"] is True
    assert "2/3" in record["detail"] and "1 spec_gap" in record["detail"]
    assert g14_record({**ENTRY, "solved": 0, "triage": {}})["passed"] is False


def test_solver_and_triage_use_the_model_layer_roles() -> None:
    assert DEFAULT_ROLES["independent_solver"][0].startswith("claude-")
    assert "triage" in DEFAULT_ROLES


def test_packaging_reads_the_recorded_calibration(tmp_path: Path) -> None:
    profile_path, run_dir, repo = make_fixture_run(tmp_path)
    profile = load_profile(profile_path)
    dest = tmp_path / "tasks" / "minirepo-1.0.0" / "shout-helper"

    assert load_calibration(run_dir) == {}
    write_task(profile, assemble_inputs(run_dir, profile, "shout-helper"), dest, repo)
    meta = tomllib.loads((dest / "task.toml").read_text())["metadata"]
    assert meta["difficulty"] == "not yet calibrated"
    assert "solve_rate" not in meta
    assert not (dest / "evidence" / "G14.json").exists()

    write_json(run_dir / "calibration.json", {"k": 3, "tasks": {"shout-helper": ENTRY}})
    write_task(profile, assemble_inputs(run_dir, profile, "shout-helper"), dest, repo)
    meta = tomllib.loads((dest / "task.toml").read_text())["metadata"]
    assert meta["difficulty"] == "medium"
    assert meta["solve_rate"] == "2/3"
    assert "claude-sonnet-5-5" in meta["calibrated_with"]
    assert read_json(dest / "evidence" / "G14.json")["data"] == ENTRY
    # The recorded calibration is the source of truth: re-packaging is byte-identical.
    assert reproduce_task(dest, tmp_path).ok


def test_committed_calibration_records_are_complete() -> None:
    """Every input the calibration replay reads is tracked by git (a fresh clone has it)."""
    import subprocess

    root = Path(__file__).resolve().parents[1]
    tracked = set(
        subprocess.run(
            ["git", "ls-files", "runs"], cwd=root, capture_output=True, text=True, check=True
        ).stdout.split()
    )
    for record in sorted(root.glob("runs/*/calibration/*/attempt*.json")):
        rel = record.relative_to(root).as_posix()
        assert rel in tracked, rel
        assert rel.replace(".json", ".patch") in tracked, rel
        if "triage" in read_json(record):
            assert rel.replace(".json", ".log") in tracked, rel
