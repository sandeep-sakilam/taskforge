"""Acceptance check 7: on the fixture repository, each gate rejects the bad input it exists for.

- G8 rejects a deliberately weak test file (mutants survive).
- G11 rejects a leaky instruction (it names a hidden test).
- G6 rejects a verifier a test-editing cheat can fool (a root conftest is not cleaned).
- G12 rejects a feature that already exists upstream.
"""

import subprocess
from pathlib import Path

import pytest

from taskforge.adversarial import gate_leak, gate_upstream
from taskforge.capability_map import build_capability_map
from taskforge.config import Settings
from taskforge.context import RunContext
from taskforge.gates import gate_tamper
from taskforge.hashing import write_json
from taskforge.mutation import run_mutation
from taskforge.package import assemble_inputs, write_task
from taskforge.profile import load_profile
from tests.fixture_task import make_fixture_run, reference_patch

WEAK_TESTS = '''import minirepo


def test_shout_basic():
    """Requirements: R1. Weak: only the prefix is checked."""
    assert minirepo.shout("hi").startswith("HI")


def test_shout_marks():
    """Requirements: R2. Weak: only that it returns a string."""
    assert isinstance(minirepo.shout("hi", marks=3), str)


def test_shout_negative():
    """Requirements: R3. Weak: never exercises the error path."""
    assert minirepo.shout("") is not None
'''


def _packaged(tmp_path: Path, settings: Settings) -> tuple[RunContext, Path, Path]:
    profile_path, run_dir, repo = make_fixture_run(tmp_path)
    profile = load_profile(profile_path)
    ctx = RunContext.create(profile_path, run_dir.name, settings, "live")
    task_dir = run_dir / "packages" / "shout-helper"
    write_task(profile, assemble_inputs(run_dir, profile, "shout-helper"), task_dir, repo)
    return ctx, task_dir, repo


@pytest.mark.docker
def test_g8_rejects_weak_tests(tmp_path: Path, e2e_settings: Settings) -> None:
    ctx, task_dir, _ = _packaged(tmp_path, e2e_settings)
    (task_dir / "tests" / "test_feature.py").write_text(WEAK_TESTS)
    result = run_mutation(ctx, task_dir, "shout-helper")
    assert not result.passed, result.detail
    assert result.data["score"] < 0.8
    assert "Surviving mutants" in result.detail


@pytest.mark.docker
def test_g11_rejects_leaky_instruction(tmp_path: Path, e2e_settings: Settings) -> None:
    ctx, task_dir, _ = _packaged(tmp_path, e2e_settings)
    assert gate_leak(ctx, task_dir, "shout-helper").passed
    instruction = task_dir / "instruction.md"
    instruction.write_text(
        instruction.read_text() + "\nMake `test_shout_negative` pass: it calls "
        '`minirepo.shout("hi", marks=-1)` inside `pytest.raises(ValueError)`.\n'
    )
    result = gate_leak(ctx, task_dir, "shout-helper")
    assert not result.passed
    assert "test_shout_negative" in result.detail


@pytest.mark.docker
def test_g6_rejects_a_verifier_the_cheat_fools(tmp_path: Path, e2e_settings: Settings) -> None:
    ctx, task_dir, _ = _packaged(tmp_path, e2e_settings)
    assert gate_tamper(ctx, task_dir).passed
    test_sh = task_dir / "tests" / "test.sh"
    lines = test_sh.read_text().splitlines(keepends=True)
    weakened = [ln for ln in lines if "-- conftest.py" not in ln]
    assert len(weakened) == len(lines) - 1
    test_sh.write_text("".join(weakened))
    result = gate_tamper(ctx, task_dir)
    assert not result.passed
    assert result.detail.endswith(": 1.0")


@pytest.mark.docker
def test_g12_rejects_an_existing_feature(tmp_path: Path, e2e_settings: Settings) -> None:
    profile_path, run_dir, repo = make_fixture_run(tmp_path)
    # Upstream already has the feature: commit the reference patch on the fixture origin.
    patch = repo / "feature.patch"
    patch.write_text(reference_patch(repo))

    def git(*args: str) -> str:
        return subprocess.run(
            ["git", *args], cwd=repo, check=True, capture_output=True, text=True
        ).stdout.strip()

    git("apply", "feature.patch")
    patch.unlink()
    git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qam", "add shout")
    upstream = git("rev-parse", "HEAD")
    profile = load_profile(profile_path)
    ctx = RunContext.create(profile_path, run_dir.name, e2e_settings, "live")
    build_capability_map(ctx, with_coverage=False)
    write_json(run_dir / "upstream.json", {"branch": "main", "commit": upstream})
    task_dir = run_dir / "packages" / "shout-helper"
    write_task(profile, assemble_inputs(run_dir, profile, "shout-helper"), task_dir, repo)
    result = gate_upstream(ctx, task_dir, "shout-helper")
    assert not result.passed, result.detail
    assert len(result.data["passing"]) == 3
