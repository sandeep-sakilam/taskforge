"""Acceptance checks on the committed submission (no Docker, no network, no keys).

Checks 1 and 2 (byte-identical reproduce, organiser nop/oracle runs) are proven by
`scripts/check_fresh_clone.sh`; check 7 by `tests/e2e/test_acceptance_fixture.py`; checks 8
and 9 by `tests/test_models.py` and `tests/test_testwriter.py`. This file covers what the
committed tasks and run records must show.
"""

from __future__ import annotations

import re
import tomllib
from pathlib import Path
from typing import Any

import pytest

from taskforge.hashing import read_json

ROOT = Path(__file__).resolve().parents[1]
TASKS = ROOT / "tasks" / "click-8.5.1"
RUN = ROOT / "runs" / "click-8.5.1-r3"
BASE = "cf19179e8e2fd54c601378cec9e0d21bb12b6fb1"
SLUGS = sorted(p.name for p in TASKS.iterdir() if p.is_dir()) if TASKS.is_dir() else []

pytestmark = pytest.mark.skipif(not SLUGS, reason="no committed click tasks")


def _report() -> dict[str, Any]:
    data = read_json(RUN / "report" / "report.json")
    assert isinstance(data, dict)
    return data


def _run_of(slug: str) -> str:
    meta = tomllib.loads((TASKS / slug / "task.toml").read_text(encoding="utf-8"))["metadata"]
    return str(meta["run_id"])


def test_five_click_tasks_shipped() -> None:
    """The submitted run shipped 5 tasks; later runs (the F19 scale run) add more."""
    accepted = read_json(RUN / "pipeline.json")["accepted"]
    assert len(accepted) == 5
    assert sorted(s for s in SLUGS if _run_of(s) == RUN.name) == sorted(accepted)
    assert len(SLUGS) >= 5


@pytest.mark.parametrize("slug", SLUGS)
def test_every_gate_passed_with_logs(slug: str) -> None:
    """Check 3: G1-G13 passed, and evidence/ holds each gate's record and the Harbor logs."""
    evidence = TASKS / slug / "evidence"
    for i in range(1, 14):
        gate = read_json(evidence / f"G{i}.json")
        assert gate["passed"] is True, f"{slug} G{i}: {gate['detail']}"
    runs = sorted(p.name for p in (evidence / "harbor").iterdir())
    assert runs == ["nop-1", "nop-2", "oracle-1", "oracle-2", "oracle-3"]


@pytest.mark.parametrize("slug", SLUGS)
def test_recorded_nop_and_oracle_rewards(slug: str) -> None:
    """Check 2 as recorded by the gauntlet (make validate re-runs it live)."""
    evidence = TASKS / slug / "evidence"
    assert read_json(evidence / "G2.json")["data"]["reward"] == 0.0
    assert read_json(evidence / "G3.json")["data"]["reward"] == 1.0
    g4 = read_json(evidence / "G4.json")["data"]
    assert [r["reward"] for r in g4["nop"]] == [0.0, 0.0]
    assert [r["reward"] for r in g4["oracle"]] == [1.0, 1.0, 1.0]


def test_variation_rules() -> None:
    """Check 4: 5 families, at least 4 change kinds, no pair over the thresholds, judge "no"."""
    report = _report()
    accepted = report["accepted"]
    assert len({r["family"] for r in accepted}) == 5
    assert len({r["change_kind"] for r in accepted}) >= 4
    variation = report["variation"]
    assert all(variation["rules"].values()), variation["rules"]
    assert len(variation["pairs"]) == 10
    assert all(p["duplicate_judge"] is False for p in variation["pairs"])


@pytest.mark.parametrize("slug", SLUGS)
def test_mutation_and_decoys(slug: str) -> None:
    """Check 5: mutation score >= 0.8 and every decoy scores below 1.0."""
    evidence = TASKS / slug / "evidence"
    assert read_json(evidence / "G8.json")["data"]["score"] >= 0.8
    decoys = read_json(evidence / "G9.json")["data"]["decoys"]
    assert len(decoys) >= 3
    assert all(d["score"] is not None and d["score"] < 1.0 for d in decoys)


@pytest.mark.parametrize("slug", SLUGS)
def test_pinned_base_commit(slug: str) -> None:
    """Check 6: the full 40-character base commit in task.toml and in the image build."""
    meta = tomllib.loads((TASKS / slug / "task.toml").read_text())["metadata"]
    assert meta["base_commit"] == BASE
    dockerfile = (TASKS / slug / "environment" / "Dockerfile").read_text()
    assert f"git fetch -q --depth 1 origin {BASE}" in dockerfile
    assert f'test "$(git rev-parse HEAD)" = "{BASE}"' in dockerfile
    assert not re.search(r"\b(main|master)\b", dockerfile.split("\n", 1)[1])


@pytest.mark.parametrize("slug", SLUGS)
def test_upstream_absence(slug: str) -> None:
    """G12 detail: no feature test passes on upstream main."""
    data = read_json(TASKS / slug / "evidence" / "G12.json")["data"]
    assert data["passing"] == []
    assert len(data["upstream"]["commit"]) == 40


def test_replay_cache_is_committed() -> None:
    """Check 1 needs the recorded model and container calls."""
    assert any((ROOT / "cache" / "llm").glob("*.json.gz"))
    assert any((ROOT / "cache" / "exec").glob("*.json.gz"))
