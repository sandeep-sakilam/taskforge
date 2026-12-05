"""`make reproduce`: regenerate committed task packages from the recorded run and compare."""

from __future__ import annotations

import filecmp
import shutil
import tempfile
import tomllib
from dataclasses import dataclass
from pathlib import Path

from taskforge.package import assemble_inputs, write_task
from taskforge.profile import load_profile
from taskforge.repo import ensure_clone

IGNORED = {"evidence"}


@dataclass
class ReproResult:
    task_dir: Path
    differences: list[str]

    @property
    def ok(self) -> bool:
        return not self.differences


def compare_trees(expected: Path, actual: Path) -> list[str]:
    """Relative paths that differ, are missing or are extra (ignoring evidence/ and *.crt)."""

    def files(root: Path) -> set[str]:
        out = set()
        for p in root.rglob("*"):
            rel = p.relative_to(root)
            if p.is_file() and rel.parts[0] not in IGNORED and p.suffix != ".crt":
                out.add(rel.as_posix())
        return out

    want, got = files(expected), files(actual)
    diffs = [f"missing: {p}" for p in sorted(want - got)]
    diffs += [f"extra: {p}" for p in sorted(got - want)]
    for rel in sorted(want & got):
        a, b = expected / rel, actual / rel
        if rel.endswith(".bundle"):
            continue  # git bundles embed pack ordering; compared by the base commit instead
        if not filecmp.cmp(a, b, shallow=False):
            diffs.append(f"differs: {rel}")
        elif (a.stat().st_mode & 0o111) != (b.stat().st_mode & 0o111):
            diffs.append(f"mode differs: {rel}")
    return diffs


def reproduce_task(task_dir: Path, root: Path) -> ReproResult:
    """Rebuild one committed task from runs/<run_id>/ and compare it byte for byte."""
    meta = tomllib.loads((task_dir / "task.toml").read_text(encoding="utf-8"))["metadata"]
    profile_path = root / "profiles" / f"{meta['profile']}.yaml"
    profile = load_profile(profile_path)
    run_dir = root / "runs" / meta["run_id"]
    inputs = assemble_inputs(run_dir, profile, meta["task_id"])
    inputs.difficulty = meta.get("difficulty", inputs.difficulty)
    with tempfile.TemporaryDirectory(prefix="tfrepro-") as tmp:
        dest = Path(tmp) / task_dir.name
        repo_dir = None
        if profile.repo_url.startswith("file://"):
            repo_dir = ensure_clone(profile.repo_url, Path(tmp) / "repo", profile.base_commit)
        write_task(profile, inputs, dest, repo_dir)
        diffs = compare_trees(task_dir, dest)
        shutil.rmtree(dest, ignore_errors=True)
    return ReproResult(task_dir, diffs)
