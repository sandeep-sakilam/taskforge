"""`make reproduce`: regenerate committed task packages from the recorded run and compare."""

from __future__ import annotations

import filecmp
import json
import shutil
import tempfile
import tomllib
from collections.abc import Callable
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


@dataclass
class ReplayResult:
    run_id: str
    accepted: list[str]
    expected: list[str]
    tasks: list[ReproResult]
    error: str | None = None
    llm_keys: frozenset[str] = frozenset()
    exec_keys: frozenset[str] = frozenset()

    @property
    def ok(self) -> bool:
        return (
            self.error is None and self.accepted == self.expected and all(t.ok for t in self.tasks)
        )


def replay_run(
    root: Path,
    run_id: str,
    task_dirs: list[Path],
    *,
    log: Callable[[str], None] = print,
    count: int | None = None,
) -> ReplayResult:
    """Re-run the whole pipeline for a committed run from its recorded model calls and
    container runs (no keys, no Docker) in a scratch folder, then compare the regenerated
    task folders with the committed ones byte for byte. Harbor gate results (G2-G4) are
    read from the committed evidence; `make validate` re-runs Harbor itself."""
    from taskforge.config import load_settings
    from taskforge.context import RunContext
    from taskforge.pipeline import package_dir, run_pipeline

    meta = tomllib.loads((task_dirs[0] / "task.toml").read_text(encoding="utf-8"))["metadata"]
    committed = root / "runs" / run_id
    pipeline = json.loads((committed / "pipeline.json").read_text(encoding="utf-8"))
    expected = list(pipeline["accepted"])[: count or None]
    with tempfile.TemporaryDirectory(prefix="tfreplay-") as tmp:
        scratch = Path(tmp)
        (scratch / "profiles").mkdir()
        profile_src = root / "profiles" / f"{meta['profile']}.yaml"
        profile_path = scratch / "profiles" / profile_src.name
        shutil.copyfile(profile_src, profile_path)
        (scratch / "cache").symlink_to((root / "cache").resolve(), target_is_directory=True)
        run_dir = scratch / "runs" / run_id
        run_dir.mkdir(parents=True)
        # The upstream head is a recorded fact of the run, not something to look up again.
        shutil.copyfile(committed / "upstream.json", run_dir / "upstream.json")
        settings = load_settings(root=scratch, backend="replay")
        ctx = RunContext.create(profile_path, run_id, settings, "replay")
        ctx.recorded_evidence = task_dirs[0].parent
        try:
            summary = run_pipeline(
                ctx,
                count or int(pipeline["count"]),
                harbor=False,
                candidates=int(pipeline.get("candidates", 16)),
                log=log,
            )
        except Exception as exc:  # report, never crash the comparison
            return ReplayResult(
                run_id,
                [],
                expected,
                [],
                f"{type(exc).__name__}: {exc}",
                frozenset(ctx.models.cache.used_keys),
                frozenset(ctx.executor.used_keys),
            )
        results = []
        for task_dir in task_dirs:
            tid = tomllib.loads((task_dir / "task.toml").read_text(encoding="utf-8"))["metadata"][
                "task_id"
            ]
            regenerated = package_dir(ctx, tid)
            if not regenerated.is_dir():
                results.append(ReproResult(task_dir, ["not regenerated"]))
                continue
            results.append(ReproResult(task_dir, compare_trees(task_dir, regenerated)))
        return ReplayResult(
            run_id,
            list(summary["accepted"]),
            expected,
            results,
            None,
            frozenset(ctx.models.cache.used_keys),
            frozenset(ctx.executor.used_keys),
        )


def prune_cache(cache_dir: Path, llm_keys: set[str], exec_keys: set[str]) -> tuple[int, int]:
    """Delete cache entries no replay used; return (llm removed, exec removed)."""
    removed = [0, 0]
    for i, (sub, keep) in enumerate((("llm", llm_keys), ("exec", exec_keys))):
        for path in sorted((cache_dir / sub).glob("*.json*")):
            key = path.name.split(".", 1)[0]
            if key not in keep:
                path.unlink()
                removed[i] += 1
    return removed[0], removed[1]
