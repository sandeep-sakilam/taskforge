"""`make validate`: the organisers' exact nop and oracle Harbor commands on every task."""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

EXPECTED = {"nop": 0.0, "oracle": 1.0}
CA_NAME = "extra-ca.crt"


@dataclass
class AgentRun:
    agent: str
    reward: float | None
    exception: str | None
    out_dir: Path
    returncode: int

    @property
    def ok(self) -> bool:
        return self.exception is None and self.reward == EXPECTED[self.agent]


@dataclass
class TaskResult:
    task_dir: Path
    runs: list[AgentRun] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return len(self.runs) == len(EXPECTED) and all(r.ok for r in self.runs)


def find_tasks(root: Path) -> list[Path]:
    """Task folders under `root` (a folder holding task.toml, at any depth up to two)."""
    if (root / "task.toml").is_file():
        return [root]
    found = {p.parent for p in root.glob("*/task.toml")}
    found |= {p.parent for p in root.glob("*/*/task.toml")}
    return sorted(found)


def harbor_bin() -> str:
    """The `harbor` executable next to the running interpreter, else the one on PATH."""
    local = Path(sys.executable).parent / "harbor"
    if local.is_file():
        return str(local)
    found = shutil.which("harbor")
    if not found:
        raise RuntimeError('harbor is not installed: pip install "harbor==0.25.*"')
    return found


def harbor_command(task_dir: Path, agent: str, out_dir: Path) -> list[str]:
    """The organisers' command, verbatim apart from the paths."""
    return [
        harbor_bin(),
        "run",
        "-p",
        str(task_dir),
        "-a",
        agent,
        "-k",
        "1",
        "-o",
        str(out_dir),
        "--no-delete",
        "-y",
    ]


def read_trial(out_dir: Path) -> tuple[float | None, str | None]:
    """Reward and exception of the single trial written under `out_dir`."""
    results = sorted(out_dir.glob("*/*/result.json"))
    if not results:
        return None, f"no trial result under {out_dir}"
    data: dict[str, Any] = json.loads(results[-1].read_text(encoding="utf-8"))
    exc = data.get("exception_info")
    exception = None
    if exc:
        exception = (
            str(exc.get("exception_type", "")) + ": " + str(exc.get("exception_message", ""))
        )
    rewards = (data.get("verifier_result") or {}).get("rewards") or {}
    reward = rewards.get("reward")
    return (float(reward) if reward is not None else None), exception


def run_agent(task_dir: Path, agent: str, out_dir: Path, timeout_sec: int = 3600) -> AgentRun:
    if out_dir.exists():
        shutil.rmtree(out_dir)
    out_dir.mkdir(parents=True)
    cmd = harbor_command(task_dir, agent, out_dir)
    with open(out_dir / "harbor.log", "w", encoding="utf-8") as log:
        log.write("$ " + " ".join(cmd) + "\n")
        log.flush()
        proc = subprocess.run(
            cmd, stdout=log, stderr=subprocess.STDOUT, timeout=timeout_sec, check=False
        )
    reward, exception = read_trial(out_dir)
    return AgentRun(agent, reward, exception, out_dir, proc.returncode)


def validate_task(task_dir: Path, jobs_root: Path, extra_ca_file: str | None = None) -> TaskResult:
    """nop then oracle on one task. An extra CA (proxy builds only) is placed in the build
    context for the run and removed afterwards; it is gitignored and never shipped."""
    result = TaskResult(task_dir)
    ca_dest = task_dir / "environment" / CA_NAME
    placed = False
    if extra_ca_file and not ca_dest.exists():
        shutil.copyfile(extra_ca_file, ca_dest)
        placed = True
    try:
        for agent in EXPECTED:
            out = jobs_root / task_dir.parent.name / task_dir.name / agent
            result.runs.append(run_agent(task_dir, agent, out))
    finally:
        if placed:
            ca_dest.unlink(missing_ok=True)
    return result


def format_reward(reward: float) -> str:
    """0.0 and 1.0 as such; partial rewards with up to 4 significant digits."""
    return f"{reward:.1f}" if reward in (0.0, 1.0) else f"{reward:.4g}"


def format_table(results: list[TaskResult]) -> str:
    rows: list[tuple[str, ...]] = [("task", "nop", "oracle", "result")]
    for res in results:
        by_agent = {r.agent: r for r in res.runs}
        cells = []
        for agent in EXPECTED:
            run = by_agent.get(agent)
            if run is None:
                cells.append("-")
            elif run.exception:
                cells.append(f"error ({run.exception[:40]})")
            else:
                cells.append("none" if run.reward is None else format_reward(run.reward))
        rows.append(
            (
                f"{res.task_dir.parent.name}/{res.task_dir.name}",
                *cells,
                "PASS" if res.ok else "FAIL",
            )
        )
    widths = [max(len(r[i]) for r in rows) for i in range(4)]
    lines = ["  ".join(c.ljust(w) for c, w in zip(row, widths, strict=True)) for row in rows]
    lines.insert(1, "  ".join("-" * w for w in widths))
    return "\n".join(lines)
