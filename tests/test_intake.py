from taskforge.intake import classify_runs


def test_classify_runs() -> None:
    runs = [
        {"a": "passed", "b": "passed", "c": "skipped", "d": "failed", "e": "passed"},
        {"a": "passed", "b": "failed", "c": "skipped", "d": "failed"},
        {"a": "passed", "b": "passed", "c": "skipped", "d": "failed", "e": "passed"},
    ]
    out = classify_runs(runs)
    assert out["regression"] == ["a"]
    assert out["flaky"] == {
        "b": ["passed", "failed", "passed"],
        "e": ["passed", "missing", "passed"],
    }
    assert out["skipped"] == ["c"]
    assert out["failing"] == {"d": "failed"}
