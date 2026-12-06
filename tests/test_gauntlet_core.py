from pathlib import Path

from taskforge.gates import (
    GateResult,
    _load_harbor_record,
    load_gate,
    per_test,
    save_gate,
    save_harbor_record,
)
from taskforge.models.client import strict_schema
from taskforge.pipeline import gate_feedback, next_card
from taskforge.reconcile import Verdict, failing_source
from tests.fixture_task import FEATURE_TESTS


def test_failing_source_extracts_only_named_tests() -> None:
    src = failing_source(FEATURE_TESTS, ["tests/test_taskforge_feature.py::test_shout_marks"])
    assert src.startswith("def test_shout_marks")
    assert "test_shout_basic" not in src


def test_gate_round_trip(tmp_path: Path) -> None:
    save_gate(tmp_path, GateResult("G2", True, "nop 0.0", {"reward": 0.0}))
    loaded = load_gate(tmp_path, "G2")
    assert loaded is not None and loaded.passed and loaded.data == {"reward": 0.0}
    assert load_gate(tmp_path, "G3") is None


def test_per_test_is_order_independent() -> None:
    a = per_test({"fail_to_pass": {"t": "failed"}, "pass_to_pass_failed": ["b", "a"]})
    b = per_test({"fail_to_pass": {"t": "failed"}, "pass_to_pass_failed": ["a", "b"]})
    assert a == b


def test_gate_feedback_routes_to_the_right_side() -> None:
    side, reason = gate_feedback([GateResult("G5", False, "collection error")])
    assert side == "tests" and "G5: collection error" in reason
    side, _ = gate_feedback([GateResult("G3", False, "oracle 0.5")])
    assert side == "implementation"


def test_next_card_prefers_a_free_family() -> None:
    selection = {
        "cards": {
            "a": {"family": "help"},
            "b": {"family": "types"},
            "c": {"family": "help"},
        }
    }
    queue = ["a", "c", "b"]
    assert next_card(selection, queue, {"help"}) == "b"
    assert next_card(selection, queue, {"help"}) == "a"
    assert queue == ["c"]
    assert next_card(selection, [], set()) is None


def test_verdict_schema_is_strict() -> None:
    schema = strict_schema(Verdict)
    assert schema["additionalProperties"] is False
    assert set(schema["required"]) == {"side", "reason", "requirement_id", "clarified_requirement"}


def test_upstream_presence_rejects_outright() -> None:
    side, _ = gate_feedback([GateResult("G12", False, "3/4 pass upstream")])
    assert side == "reject"
    side, _ = gate_feedback([GateResult("G13", False, "lint")])
    assert side == "implementation"


def test_harbor_record_keeps_g2_to_g4_for_unpublished_tasks(tmp_path: Path) -> None:
    path = tmp_path / "harbor.json"
    results = [GateResult(g, True, f"{g} ok") for g in ("G1", "G2", "G3", "G4")]
    save_harbor_record(path, results)
    loaded = _load_harbor_record(path, "G3")
    assert loaded is not None and loaded.passed and loaded.detail == "G3 ok"
    assert _load_harbor_record(path, "G1") is None
    assert _load_harbor_record(tmp_path / "none.json", "G2") is None
    assert _load_harbor_record(None, "G2") is None


def test_committed_gauntlet_rejections_have_a_harbor_record() -> None:
    import json

    root = Path(__file__).resolve().parents[1]
    for status_file in root.glob("runs/*/tasks/*/status.json"):
        status = json.loads(status_file.read_text(encoding="utf-8"))
        if status["state"] == "rejected" and status.get("history"):
            assert (status_file.parent / "harbor.json").is_file(), status_file
