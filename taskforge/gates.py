"""Validation gauntlet, part 1: G1 build, G2 baseline, G3 oracle, G4 repeatability,
G5 fail-for-the-right-reason, G6 tamper, G7 network off.

Harbor gates (G2-G4) run the organisers' commands; their results are recorded in the task's
`evidence/` folder. Container gates (G1, G5-G7) go through the exec cache, so they replay.
"""

from __future__ import annotations

import json
import shutil
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from taskforge.context import RunContext
from taskforge.execution import ExecRequest, ExecResult
from taskforge.hashing import read_json, write_json
from taskforge.testrun import run_tests
from taskforge.validate import run_agent

REQUIRED = ("G1", "G2", "G3", "G4", "G5", "G6", "G7")


@dataclass
class GateResult:
    gate: str
    passed: bool
    detail: str
    data: dict[str, Any] = field(default_factory=dict)
    required: bool = True

    def to_json(self) -> dict[str, Any]:
        return {
            "gate": self.gate,
            "passed": self.passed,
            "required": self.required,
            "detail": self.detail,
            "data": self.data,
        }


def save_gate(task_dir: Path, result: GateResult) -> GateResult:
    write_json(task_dir / "evidence" / f"{result.gate}.json", result.to_json())
    return result


def load_gate(task_dir: Path, gate: str) -> GateResult | None:
    path = task_dir / "evidence" / f"{gate}.json"
    if not path.is_file():
        return None
    d = read_json(path)
    return GateResult(d["gate"], d["passed"], d["detail"], d.get("data", {}), d["required"])


# --- verifier runs inside our own executor (replayable) ---------------------------------


def _task_files(task_dir: Path) -> dict[str, str]:
    files: dict[str, str] = {}
    for sub in ("tests", "solution"):
        for path in sorted((task_dir / sub).glob("*")):
            if path.is_file():
                files[f"{sub}/{path.name}"] = path.read_text(encoding="utf-8")
    return files


def run_verifier(
    ctx: RunContext,
    task_dir: Path,
    *,
    agent_script: str,
    label: str,
    network: bool = False,
    repeat: int = 0,
) -> tuple[float | None, dict[str, Any], ExecResult]:
    """Mimic a Harbor trial in the task image: upload solution/ and tests/, run the agent
    script in the work dir, then `bash /tests/test.sh`; return the reward and grading."""
    workdir = ctx.profile.environment.workdir
    log_name = f"{ctx.profile.test.adapter}.log"
    script = "\n".join(
        [
            "set -u",
            "mkdir -p /tests /solution /logs/verifier",
            "cp -r /tf/in/tests/. /tests/ && cp -r /tf/in/solution/. /solution/",
            "chmod +x /tests/test.sh /solution/solve.sh",
            f"cd {workdir}",
            "(",
            agent_script,
            ") > /tf/out/agent.log 2>&1",
            "bash /tests/test.sh > /tf/out/test.log 2>&1",
            "cp /logs/verifier/reward.txt /tf/out/reward.txt 2>/dev/null",
            "cp /logs/verifier/grading.json /tf/out/grading.json 2>/dev/null",
            f"tail -c 20000 /logs/verifier/{log_name} > /tf/out/{log_name} 2>/dev/null",
            "true",
        ]
    )
    result = ctx.executor.run(
        ExecRequest(
            image=ctx.env_image,
            script=script + "\n",
            files=_task_files(task_dir),
            collect=("reward.txt", "grading.json", "agent.log", log_name),
            network=network,
            timeout_sec=ctx.profile.test.timeout_sec + 600,
            label=label,
            repeat=repeat,
        )
    )
    raw = result.outputs.get("reward.txt", "").strip()
    reward = float(raw) if raw else None
    grading_raw = result.outputs.get("grading.json", "").strip()
    grading = json.loads(grading_raw) if grading_raw else {}
    return reward, grading, result


# --- gates -------------------------------------------------------------------------------


def gate_build(ctx: RunContext) -> GateResult:
    """G1: the image builds and HEAD in the container is the recorded base commit."""
    result = ctx.executor.run(
        ExecRequest(
            image=ctx.env_image,
            script=f"cd {ctx.profile.environment.workdir} && git rev-parse HEAD\n",
            label="g1-head",
        )
    )
    head = result.stdout.strip()
    ok = result.exit_code == 0 and head == ctx.profile.base_commit
    return GateResult(
        "G1", ok, f"HEAD in the task image is {head or '?'}", {"head": head, "image": ctx.env_image}
    )


def per_test(grading: dict[str, Any]) -> dict[str, Any]:
    """The comparable per-test outcome of a grading record."""
    return {
        "fail_to_pass": grading.get("fail_to_pass", {}),
        "pass_to_pass_failed": sorted(grading.get("pass_to_pass_failed", [])),
    }


def _harbor_grading(out_dir: Path) -> dict[str, Any]:
    found = sorted(out_dir.glob("*/*/verifier/grading.json"))
    if not found:
        return {}
    value = json.loads(found[-1].read_text(encoding="utf-8"))
    assert isinstance(value, dict)
    return value


HARBOR_LOGS = (
    "reward.txt",
    "grading.json",
    "pytest.log",
    "vitest.log",
    "ctest.log",
    "configure.log",
    "test-stdout.txt",
    "restore.log",
)


def collect_harbor_logs(out_dir: Path, dest: Path) -> None:
    """Keep a Harbor trial's verifier logs and result (not the bulky JUnit XML) in evidence."""
    trials = sorted(p.parent for p in out_dir.glob("*/*/result.json"))
    if not trials:
        return
    trial = trials[-1]
    dest.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(trial / "result.json", dest / "result.json")
    for name in HARBOR_LOGS:
        src = trial / "verifier" / name
        if src.is_file():
            shutil.copyfile(src, dest / name)


def harbor_gates(task_dir: Path, jobs_root: Path, extra_ca_file: str | None) -> list[GateResult]:
    """G2, G3 and G4 with the organisers' Harbor commands: nop 2 times, oracle 3 times."""
    from taskforge.validate import CA_NAME

    ca_dest = task_dir / "environment" / CA_NAME
    placed = bool(extra_ca_file) and not ca_dest.exists()
    if placed and extra_ca_file:
        shutil.copyfile(extra_ca_file, ca_dest)
    runs: dict[str, list[dict[str, Any]]] = {"nop": [], "oracle": []}
    try:
        for agent, count in (("nop", 2), ("oracle", 3)):
            for i in range(count):
                out = jobs_root / task_dir.name / f"{agent}-{i + 1}"
                run = run_agent(task_dir, agent, out)
                collect_harbor_logs(out, task_dir / "evidence" / "harbor" / f"{agent}-{i + 1}")
                grading = _harbor_grading(out)
                runs[agent].append(
                    {
                        "reward": run.reward,
                        "exception": run.exception,
                        "job": str(out),
                        "grading": per_test(grading),
                        "counts": {
                            k: grading.get(k)
                            for k in (
                                "fail_to_pass_passed",
                                "fail_to_pass_total",
                                "pass_to_pass_failed_count",
                                "pass_to_pass_total",
                            )
                        },
                    }
                )
    finally:
        if placed:
            ca_dest.unlink(missing_ok=True)
    nop, oracle = runs["nop"][0], runs["oracle"][0]
    f2p_nop = nop["grading"]["fail_to_pass"]
    g2_ok = (
        nop["exception"] is None
        and nop["reward"] == 0.0
        and bool(f2p_nop)
        and all(v != "passed" for v in f2p_nop.values())
        and not nop["grading"]["pass_to_pass_failed"]
    )
    g3_ok = oracle["exception"] is None and oracle["reward"] == 1.0
    same = all(r["grading"] == runs[a][0]["grading"] for a in runs for r in runs[a]) and all(
        r["reward"] == runs[a][0]["reward"] for a in runs for r in runs[a]
    )
    rewards = {a: [r["reward"] for r in rs] for a, rs in runs.items()}
    return [
        GateResult("G2", g2_ok, f"nop reward {nop['reward']}; {nop['counts']}", nop),
        GateResult("G3", g3_ok, f"oracle reward {oracle['reward']}; {oracle['counts']}", oracle),
        GateResult("G4", same, f"rewards {rewards}; per-test results identical: {same}", runs),
    ]


def gate_fail_reason(ctx: RunContext, task_dir: Path) -> GateResult:
    """G5: at base the feature file collects and every feature test fails on its own."""
    from taskforge.package import task_test_file

    profile = ctx.profile
    f2p: list[str] = read_json(task_dir / "tests" / "fail_to_pass.json")
    feature = profile.test.feature_test_file
    run = run_tests(
        ctx.executor,
        profile,
        ctx.env_image,
        test_files={feature: task_test_file(task_dir, profile).read_text(encoding="utf-8")},
        targets=[feature],
        label=f"g5:{task_dir.name}",
    )
    outcomes = {t: run.results.get(t, "missing") for t in f2p}
    language = ctx.language
    if not language.tests_load_at_base:
        # A compiled test file cannot build before the feature exists. The right reason is
        # that it does not compile because, and only because, the new names are missing.
        from taskforge.capability_map import load_capability_map

        known = language.public_names(load_capability_map(ctx.run_dir), profile.public_package)
        problems = language.base_compile_problems(run.log, known)
        compiled = not language.collection_error(run.log)
        ran = [t for t in f2p if t in run.results]
        ok = bool(f2p) and not compiled and not problems and not ran
        detail = (
            f"{len(f2p)} feature tests; the test file does not compile at base, and every "
            "compiler error is about a name the feature adds"
            if ok
            else "not failing for the right reason at base: "
            + ("the test file compiled; " if compiled else "")
            + (f"tests ran: {ran[:5]}; " if ran else "")
            + (f"errors not about a new name: {problems[:3]}" if problems else "")
        )
        return GateResult(
            "G5", ok, detail, {"outcomes": outcomes, "compile_problems": problems[:20]}
        )
    bad = {t: o for t, o in outcomes.items() if o != "failed"}
    errors = [t for t, o in run.results.items() if o == "error"]
    ok = bool(f2p) and not bad and not errors
    detail = (
        f"{len(f2p)} feature tests, all fail individually at base"
        if ok
        else f"not failing cleanly at base: {dict(list(bad.items())[:5])} errors={errors[:5]}"
    )
    return GateResult("G5", ok, detail, {"outcomes": outcomes, "errors": errors})


def gate_tamper(ctx: RunContext, task_dir: Path) -> GateResult:
    """G6: editing and adding tests cannot fake a pass."""
    reward, grading, _ = run_verifier(
        ctx, task_dir, agent_script=ctx.language.cheat_script(), label=f"g6:{task_dir.name}"
    )
    ok = reward is not None and reward < 1.0
    return GateResult(
        "G6", ok, f"reward after the tamper attempt: {reward}", {"grading": per_test(grading)}
    )


def gate_network_off(ctx: RunContext, task_dir: Path) -> GateResult:
    """G7: the oracle still scores 1.0 with networking disabled."""
    reward, grading, _ = run_verifier(
        ctx,
        task_dir,
        agent_script="bash /solution/solve.sh",
        label=f"g7:{task_dir.name}",
        network=False,
    )
    ok = reward == 1.0
    return GateResult(
        "G7", ok, f"oracle reward with --network none: {reward}", {"grading": per_test(grading)}
    )


HARBOR_GATES = ("G2", "G3", "G4")


def save_harbor_record(path: Path, results: list[GateResult]) -> None:
    """Keep a task's latest Harbor results (G2-G4) in the committed run record, so replay
    can read them for a task that was rejected and therefore never published."""
    write_json(path, {r.gate: r.to_json() for r in results if r.gate in HARBOR_GATES})


def _load_harbor_record(path: Path | None, gate: str) -> GateResult | None:
    if path is None or not path.is_file():
        return None
    d = read_json(path).get(gate)
    if d is None:
        return None
    return GateResult(d["gate"], d["passed"], d["detail"], d.get("data", {}), d["required"])


def run_core_gates(
    ctx: RunContext,
    task_dir: Path,
    *,
    harbor: bool = True,
    jobs_root: Path | None = None,
    harbor_record: Path | None = None,
) -> list[GateResult]:
    """Run G1-G7 and record each in evidence/. With harbor=False, G2-G4 are read from
    evidence (replay), or from `harbor_record` for a task that was never published; a
    missing record counts as failed. With harbor=True the results are also written to
    `harbor_record` when given."""
    results = [gate_build(ctx)]
    if harbor:
        jobs = jobs_root or ctx.settings.root / "jobs" / "gauntlet" / ctx.run_id
        ran = harbor_gates(task_dir, jobs, ctx.settings.extra_ca_file)
        if harbor_record is not None:
            save_harbor_record(harbor_record, ran)
        results += ran
    else:
        source = task_dir
        if ctx.recorded_evidence is not None:
            source = ctx.recorded_evidence / task_dir.name
        for gate in HARBOR_GATES:
            res = load_gate(source, gate) or _load_harbor_record(harbor_record, gate)
            results.append(res or GateResult(gate, False, "no recorded Harbor result"))
    results += [
        gate_fail_reason(ctx, task_dir),
        gate_tamper(ctx, task_dir),
        gate_network_off(ctx, task_dir),
    ]
    for res in results:
        save_gate(task_dir, res)
    return results
