"""Run a repository's tests inside its environment image through the executor."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from taskforge.adapters import get_adapter
from taskforge.execution import ExecRequest, ExecResult, Executor
from taskforge.hashing import read_json
from taskforge.profile import Profile


def grader_source() -> str:
    return (Path(__file__).resolve().parent / "grading.py").read_text(encoding="utf-8")


@dataclass
class TestRun:
    results: dict[str, str]
    exec_result: ExecResult
    log: str

    def outcome(self, test_id: str) -> str:
        return self.results.get(test_id, "missing")

    @property
    def collection_errors(self) -> bool:
        return "ERROR collecting" in self.log or "errors during collection" in self.log


def run_tests(
    executor: Executor,
    profile: Profile,
    image: str,
    *,
    patches: list[str] | None = None,
    test_files: dict[str, str] | None = None,
    targets: list[str] | None = None,
    label: str = "tests",
    repeat: int = 0,
    network: bool = False,
    timeout_sec: int | None = None,
) -> TestRun:
    """Apply `patches`, add `test_files` (repo path -> content), run `targets`, parse results.

    A patch that does not apply is reported in the log and leaves the tree unchanged, so the
    affected tests fail rather than the run crashing.
    """
    adapter = get_adapter(profile)
    files: dict[str, str] = {"grade.py": grader_source()}
    files.update({f"cfg/{k}": v for k, v in adapter.config_files().items()})
    lines = ["set -u", f"cd {profile.environment.workdir}", ": > /tf/out/run.log"]
    for i, patch in enumerate(patches or []):
        name = f"patch_{i}.diff"
        files[name] = patch
        lines.append(
            f"git apply --whitespace=nowarn /tf/in/{name} >> /tf/out/run.log 2>&1 "
            f"|| echo 'PATCH FAILED: {name}' >> /tf/out/run.log"
        )
    for i, (repo_path, content) in enumerate(sorted((test_files or {}).items())):
        name = f"testfile_{i}"
        files[name] = content
        lines.append(f"mkdir -p \"$(dirname '{repo_path}')\" && cp /tf/in/{name} '{repo_path}'")
    chosen = targets or profile.test.suite_paths
    cmd = adapter.run_command("/tf/in/cfg", "/tf/out/junit.xml", chosen)
    lines.append(f'{cmd} >> /tf/out/run.log 2>&1; echo "exit=$?" >> /tf/out/run.log')
    lines.append(
        f"python3 /tf/in/grade.py summarize --junit /tf/out/junit.xml --scheme {adapter.scheme} "
        "> /tf/out/results.json"
    )
    lines.append("tail -c 20000 /tf/out/run.log > /tf/out/log.txt")
    request = ExecRequest(
        image=image,
        script="\n".join(lines) + "\n",
        files=files,
        collect=("results.json", "log.txt"),
        network=network,
        timeout_sec=timeout_sec or profile.test.timeout_sec,
        label=label,
        repeat=repeat,
    )
    result = executor.run(request)
    raw = result.outputs.get("results.json", "").strip()
    results: dict[str, str] = {}
    if raw:
        import json

        results = json.loads(raw)
    return TestRun(results=results, exec_result=result, log=result.outputs.get("log.txt", ""))


def load_results(path: Path) -> dict[str, str]:
    value = read_json(path)
    assert isinstance(value, dict)
    return {str(k): str(v) for k, v in value.items()}
