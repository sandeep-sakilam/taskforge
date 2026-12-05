"""A complete recorded run for the fixture repo: spec, reference patch, tests, baseline."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

from taskforge.hashing import write_json
from taskforge.spec import save_spec, spec_dir
from tests.fixture_repo import make_fixture_profile
from tests.test_spec import make_spec

FEATURE_TESTS = '''import pytest

import minirepo


def test_shout_basic():
    """Requirements: R1. One mark by default."""
    assert minirepo.shout("hi") == "HI!"


def test_shout_marks():
    """Requirements: R2. Several marks."""
    assert minirepo.shout("hi", marks=3) == "HI!!!"


def test_shout_negative():
    """Requirements: R3. Negative marks are rejected."""
    with pytest.raises(ValueError, match="marks must be >= 0"):
        minirepo.shout("hi", marks=-1)
'''

SHOUT = '''

def shout(text: str, marks: int = 1) -> str:
    """Upper-case `text` and append `marks` exclamation marks.

    :param text: the text.
    :param marks: how many exclamation marks to append.
    """
    if marks < 0:
        raise ValueError("marks must be >= 0")
    return text.upper() + "!" * marks
'''


def _git(repo: Path, *args: str) -> str:
    return subprocess.run(
        ["git", *args], cwd=repo, check=True, capture_output=True, text=True
    ).stdout


def reference_patch(repo: Path) -> str:
    """The shout feature as a git diff against the fixture base commit."""
    text = repo / "src" / "minirepo" / "text.py"
    init = repo / "src" / "minirepo" / "__init__.py"
    original = text.read_text(), init.read_text()
    try:
        text.write_text(original[0] + SHOUT)
        init.write_text(
            original[1]
            .replace("import slugify, truncate", "import shout, slugify, truncate")
            .replace('["parse_size", "slugify"', '["parse_size", "shout", "slugify"')
        )
        return _git(repo, "diff")
    finally:
        text.write_text(original[0])
        init.write_text(original[1])


def regression_ids(repo: Path) -> list[str]:
    """Node ids of the fixture suite, collected locally."""
    out = subprocess.run(
        [sys.executable, "-m", "pytest", "--collect-only", "-q", "-p", "no:cacheprovider", "tests"],
        cwd=repo,
        env={**os.environ, "PYTHONPATH": str(repo / "src")},
        check=True,
        capture_output=True,
        text=True,
    ).stdout
    return sorted(line for line in out.splitlines() if "::" in line)


def make_fixture_run(root: Path, run_id: str = "fx") -> tuple[Path, Path, Path]:
    """Lay out profiles/, runs/<run_id>/ under `root`; return (profile, run_dir, repo)."""
    (root / "profiles").mkdir(parents=True, exist_ok=True)
    profile_tmp, repo, _commit = make_fixture_profile(root / "fixture")
    profile = root / "profiles" / "minirepo.yaml"
    profile.write_text(profile_tmp.read_text())
    run_dir = root / "runs" / run_id
    spec = make_spec(id="shout-helper")
    save_spec(run_dir, spec)
    folder = spec_dir(run_dir, spec.id)
    (folder / "solution.attempt1.patch").write_text("stale first attempt\n")
    (folder / "solution.attempt2.patch").write_text(reference_patch(repo))
    (folder / "test_feature.attempt1.py").write_text(FEATURE_TESTS)
    feature = "tests/test_taskforge_feature.py"
    base_runs = {
        f"{feature}::{n}": "failed"
        for n in ("test_shout_basic", "test_shout_marks", "test_shout_negative")
    }
    write_json(folder / "testwriter.attempt1.json", {"base_runs": [base_runs]})
    write_json(run_dir / "intake" / "baseline.json", {"regression": regression_ids(repo)})
    return profile, run_dir, repo
