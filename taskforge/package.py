"""Harbor packager: write a task folder from the final spec, patch and tests."""

from __future__ import annotations

import json
import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from taskforge import __version__
from taskforge.environment import make_bundle, render_dockerfile, render_template, uses_bundle
from taskforge.hashing import read_json, write_json
from taskforge.intake import load_baseline
from taskforge.profile import Profile
from taskforge.spec import FeatureSpec, load_spec, render_instruction, spec_dir
from taskforge.testrun import grader_source
from taskforge.testwriter import feature_test_ids, render_test_sh


@dataclass
class TaskInputs:
    spec: FeatureSpec
    patch: str
    test_file: str
    fail_to_pass: list[str]
    pass_to_pass: list[str]
    run_id: str
    difficulty: str = "not yet calibrated"
    # The recorded calibration of this task (runs/<run>/calibration.json), if any.
    calibration: dict[str, Any] | None = None


def task_slug(task_id: str) -> str:
    return task_id


def tasks_root(profile: Profile, root: Path) -> Path:
    """Where accepted tasks for this profile are committed: tasks/<repo>-<tag>/."""
    return root / "tasks" / f"{profile.name}-{profile.base_ref}"


def task_test_file(task_dir: Path, profile: Profile) -> Path:
    """The hidden feature test file inside a task folder."""
    return task_dir / "tests" / f"test_feature{profile.feature_suffix}"


def latest_attempt(folder: Path, stem: str, suffix: str) -> Path:
    """The highest-numbered `<stem>.attemptN<suffix>` file in `folder`."""
    found: list[tuple[int, Path]] = []
    for path in folder.glob(f"{stem}.attempt*{suffix}"):
        number = path.name[len(stem) + len(".attempt") : -len(suffix)]
        if number.isdigit():
            found.append((int(number), path))
    if not found:
        raise FileNotFoundError(f"no {stem}.attemptN{suffix} in {folder}")
    return max(found)[1]


def assemble_inputs(run_dir: Path, profile: Profile, task_id: str) -> TaskInputs:
    """Collect the latest spec, patch and tests of a task from its run folder."""
    folder = spec_dir(run_dir, task_id)
    spec = load_spec(run_dir, task_id)
    patch = latest_attempt(folder, "solution", ".patch").read_text(encoding="utf-8")
    test_path = latest_attempt(folder, "test_feature", profile.feature_suffix)
    stem = test_path.name.replace("test_feature", "testwriter").removesuffix(profile.feature_suffix)
    record = read_json(test_path.with_name(stem + ".json"))
    assert isinstance(record, dict)
    runs = record.get("base_runs") or []
    if not runs:
        raise ValueError(f"{task_id}: the test writer recorded no run at base")
    at_base = runs[-1]
    feature = feature_test_ids(at_base, profile.test.feature_test_file)
    if not feature:
        from taskforge.languages import language_for

        language = language_for(profile)
        if not language.tests_load_at_base:
            # The test file could not compile at base, so the run listed none of its tests:
            # every test in the file is a feature test, failing at base.
            source = test_path.read_text(encoding="utf-8")
            feature = sorted(
                f"{profile.test.feature_test_file}::{key}"
                for key in language.requirement_tags(source)
            )
    # A feature test that already passes at base checks kept behaviour: it guards against
    # regressions (pass-to-pass) and must not count towards the fail-to-pass set.
    f2p = [t for t in feature if at_base.get(t) != "passed"]
    kept = [t for t in feature if at_base.get(t) == "passed"]
    baseline = load_baseline(run_dir)
    from taskforge.calibration import load_calibration

    calibration = load_calibration(run_dir).get("tasks", {}).get(task_id)
    return TaskInputs(
        spec=spec,
        patch=patch,
        test_file=test_path.read_text(encoding="utf-8"),
        fail_to_pass=f2p,
        pass_to_pass=[*baseline["regression"], *kept],
        run_id=run_dir.name,
        difficulty=calibration["difficulty"] if calibration else "not yet calibrated",
        calibration=calibration,
    )


def _toml_str(text: str) -> str:
    return text.replace("\\", "\\\\").replace('"', '\\"').replace("\n", " ")


def _json_list(items: list[str]) -> str:
    return json.dumps(sorted(items), indent=1, ensure_ascii=False) + "\n"


def write_task(
    profile: Profile, inputs: TaskInputs, dest: Path, repo_dir: Path | None = None
) -> Path:
    """Write the Harbor task folder for one task (replacing any previous one, keeping
    nothing but what the inputs determine, so the output is byte-reproducible)."""
    spec = inputs.spec
    evidence = dest / "evidence"
    keep_evidence = evidence.is_dir()
    if dest.exists():
        for child in dest.iterdir():
            if child.name == "evidence":
                continue
            if child.is_dir():
                shutil.rmtree(child)
            else:
                child.unlink()
    dest.mkdir(parents=True, exist_ok=True)
    (dest / "instruction.md").write_text(render_instruction(spec), encoding="utf-8")
    (dest / "task.toml").write_text(
        render_template(
            "task.toml.j2",
            trim=True,
            name=f"{profile.name}-{task_slug(spec.id)}",
            profile=profile.name,
            description=_toml_str(spec.title),
            keywords=[profile.name, spec.family, spec.change_kind],
            repo_url=profile.repo_url,
            base_commit=profile.base_commit,
            base_ref=profile.base_ref,
            license=profile.license,
            version=__version__,
            run_id=inputs.run_id,
            task_id=spec.id,
            family=spec.family,
            change_kind=spec.change_kind,
            difficulty=inputs.difficulty,
            calibration=inputs.calibration,
            n_f2p=len(inputs.fail_to_pass),
            n_p2p=len(inputs.pass_to_pass),
            verifier_timeout=max(1800, profile.test.timeout_sec + 300),
            agent_timeout=3600,
        ),
        encoding="utf-8",
    )
    env = dest / "environment"
    env.mkdir()
    (env / "Dockerfile").write_text(render_dockerfile(profile), encoding="utf-8")
    if uses_bundle(profile) and repo_dir is not None:
        make_bundle(repo_dir, env / "repo.bundle")
    sol = dest / "solution"
    sol.mkdir()
    (sol / "solve.sh").write_text(
        render_template("solve.sh.j2", workdir=profile.environment.workdir), encoding="utf-8"
    )
    (sol / "solve.sh").chmod(0o755)
    (sol / "solution.patch").write_text(inputs.patch, encoding="utf-8")
    tests = dest / "tests"
    tests.mkdir()
    (tests / "test.sh").write_text(render_test_sh(profile), encoding="utf-8")
    (tests / "test.sh").chmod(0o755)
    (tests / "grade.py").write_text(grader_source(), encoding="utf-8")
    task_test_file(dest, profile).write_text(inputs.test_file, encoding="utf-8")
    (tests / "fail_to_pass.json").write_text(_json_list(inputs.fail_to_pass), encoding="utf-8")
    (tests / "pass_to_pass.json").write_text(_json_list(inputs.pass_to_pass), encoding="utf-8")
    if not keep_evidence:
        evidence.mkdir()
    if inputs.calibration:
        from taskforge.calibration import g14_record

        write_json(evidence / "G14.json", g14_record(inputs.calibration))
    return dest
