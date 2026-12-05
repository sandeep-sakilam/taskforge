"""Run statistics are computed from committed run records only."""

from __future__ import annotations

from pathlib import Path

from taskforge.hashing import write_json
from taskforge.stats import all_stats, render_markdown, run_stats

ROOT = Path(__file__).resolve().parents[1]

ALL_PASS = {f"G{n}": True for n in range(1, 14)}


def _fake_run(root: Path) -> Path:
    d = root / "runs" / "click-x"
    write_json(
        d / "manifest.json",
        {
            "profile": "click",
            "base_ref": "8.5.1",
            "started_at": "2026-01-01T10:00:00+00:00",
            "finished_at": "2026-01-01T11:00:00+00:00",
        },
    )
    write_json(d / "pipeline.json", {"accepted": ["a", "b"], "rejected": ["c"], "count": 2})
    write_json(
        d / "ideation" / "selection.json",
        {
            "generated": 10,
            "after_filter": 8,
            "dropped": [
                {"reasons": ["too small (3 lines)"]},
                {"reasons": ["already exists upstream: ['x']", "too small (2 lines)"]},
            ],
        },
    )
    write_json(d / "cost.json", {"recorded_usd": 9.0, "calls": 50, "by_role": {"ideation": 1}})
    write_json(d / "prior.json", [{"id": "p"}])
    write_json(
        d / "tasks" / "a" / "status.json",
        {"state": "accepted", "seconds": 100, "history": [{"gates": ALL_PASS}]},
    )
    write_json(
        d / "tasks" / "b" / "status.json",
        {
            "state": "accepted",
            "seconds": 300,
            "history": [{"gates": {**ALL_PASS, "G10": False}}, {"gates": ALL_PASS}],
        },
    )
    write_json(
        d / "tasks" / "c" / "status.json",
        {"state": "rejected", "reason": "tests disagree", "history": []},
    )
    write_json(
        d / "calibration.json", {"tasks": {"a": {"solve_rate": 1.0}, "b": {"solve_rate": 0.5}}}
    )
    return d


def test_run_stats(tmp_path: Path) -> None:
    s = run_stats(_fake_run(tmp_path))
    assert s["attempted"] == 3
    assert s["accepted"] == 2
    assert s["acceptance_rate"] == 0.667
    assert s["filter_yield"] == 0.8
    assert s["drop_reasons"] == {
        "too small (3 lines)": 1,
        "already exists upstream": 1,
        "too small (2 lines)": 1,
    }
    assert s["first_round_accepts"] == 1
    assert s["gate_failures"] == {"G10": 1}
    assert s["rejected"] == {"c": "tests disagree"}
    assert s["cost_per_accepted_usd"] == 4.5
    assert s["wall_seconds"] == 3600
    assert s["mean_task_seconds"] == 200
    assert s["mean_solve_rate"] == 0.75
    assert s["prior_candidates"] == 1
    text = render_markdown([s])
    assert (
        "| click-x | 1 | 10 | 8 | 3 | 2 | 0.667 | 1 | 1 | $9.00 | $4.50 | 60 min | 0.75 |" in text
    )
    assert "rejected `c`: tests disagree" in text


def test_committed_runs_have_stats() -> None:
    stats = all_stats(ROOT)
    assert {"click-8.5.1-r3", "zod-v4.5.4-r1"} <= {s["run"] for s in stats}
    for s in stats:
        assert s["accepted"] >= 1
        assert s["cost_usd"] > 0


def test_committed_stats_file_is_current() -> None:
    assert (ROOT / "STATS.md").read_text(encoding="utf-8") == render_markdown(all_stats(ROOT))
