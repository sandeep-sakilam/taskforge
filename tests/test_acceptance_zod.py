"""Acceptance check 11 on the committed zod tasks (no Docker, no network, no keys): the same
pipeline, given `profiles/zod.yaml`, shipped 2 TypeScript tasks that pass G1-G13. Byte-identical
regeneration of both runs from one commit is checked by `make reproduce`."""

from __future__ import annotations

import tomllib
from pathlib import Path

import pytest

from taskforge.hashing import read_json
from taskforge.profile import load_profile

ROOT = Path(__file__).resolve().parents[1]
TASKS = ROOT / "tasks" / "zod-v4.5.4"
RUN = ROOT / "runs" / "zod-v4.5.4-r1"
SLUGS = sorted(p.name for p in TASKS.iterdir() if p.is_dir()) if TASKS.is_dir() else []

pytestmark = pytest.mark.skipif(not SLUGS, reason="no committed zod tasks")


def test_two_zod_tasks_shipped_from_the_zod_profile() -> None:
    assert len(SLUGS) == 2
    assert len(read_json(RUN / "pipeline.json")["accepted"]) == 2
    profile = load_profile(ROOT / "profiles" / "zod.yaml")
    manifest = read_json(RUN / "manifest.json")
    assert manifest["base_commit"] == profile.base_commit


@pytest.mark.parametrize("slug", SLUGS)
def test_every_gate_passed(slug: str) -> None:
    evidence = TASKS / slug / "evidence"
    for i in range(1, 14):
        gate = read_json(evidence / f"G{i}.json")
        assert gate["passed"] is True, f"{slug} G{i}: {gate['detail']}"
    assert read_json(evidence / "G2.json")["data"]["reward"] == 0.0
    assert read_json(evidence / "G3.json")["data"]["reward"] == 1.0
    assert read_json(evidence / "G8.json")["data"]["score"] >= 0.8
    decoys = read_json(evidence / "G9.json")["data"]["decoys"]
    assert decoys and all(d["score"] is not None and d["score"] < 1.0 for d in decoys)
    assert read_json(evidence / "G12.json")["data"]["passing"] == []


@pytest.mark.parametrize("slug", SLUGS)
def test_typescript_task_layout(slug: str) -> None:
    task = TASKS / slug
    meta = tomllib.loads((task / "task.toml").read_text())["metadata"]
    profile = load_profile(ROOT / "profiles" / "zod.yaml")
    assert meta["base_commit"] == profile.base_commit
    assert (task / "tests" / "test_feature.test.ts").is_file()
    assert "vitest" in (task / "tests" / "test.sh").read_text()
