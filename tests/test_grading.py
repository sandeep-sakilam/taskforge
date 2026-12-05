from pathlib import Path

import pytest

from taskforge.grading import compute_reward, grade, main, parse_junit

JUNIT = """<?xml version="1.0" encoding="utf-8"?>
<testsuites><testsuite name="pytest">
<testcase classname="tests.test_a" name="test_ok" file="tests/test_a.py" line="1" time="0.1"/>
<testcase classname="tests.test_a" name="test_bad[x-1]" file="tests/test_a.py" line="2">
  <failure message="boom">trace</failure></testcase>
<testcase classname="tests.test_a.TestK" name="test_m" file="tests/test_a.py" line="3"/>
<testcase classname="tests.sub.test_b" name="test_skip" file="tests/sub/test_b.py" line="4">
  <skipped message="no"/></testcase>
<testcase classname="tests.sub.test_b" name="test_err" file="tests/sub/test_b.py" line="5"/>
<testcase classname="tests.sub.test_b" name="test_err" file="tests/sub/test_b.py" line="5">
  <error message="teardown"/></testcase>
<testcase classname="" name="tests.test_broken"><error message="collection failure"/></testcase>
</testsuite></testsuites>
"""


@pytest.fixture()
def junit(tmp_path: Path) -> Path:
    path = tmp_path / "junit.xml"
    path.write_text(JUNIT)
    return path


def test_parse_junit_node_ids(junit: Path) -> None:
    results = parse_junit(str(junit), "pytest")
    assert results == {
        "tests/test_a.py::test_ok": "passed",
        "tests/test_a.py::test_bad[x-1]": "failed",
        "tests/test_a.py::TestK::test_m": "passed",
        "tests/sub/test_b.py::test_skip": "skipped",
        "tests/sub/test_b.py::test_err": "error",
    }


def test_reward_all_pass() -> None:
    r = compute_reward({"f1": "passed", "f2": "passed", "p": "passed"}, ["f1", "f2"], ["p"])
    assert r["reward"] == 1.0


def test_reward_partial() -> None:
    r = compute_reward({"f1": "passed", "f2": "failed", "p": "passed"}, ["f1", "f2"], ["p"])
    assert r["reward"] == 0.5


def test_reward_none_pass() -> None:
    r = compute_reward({"f1": "failed", "p": "passed"}, ["f1"], ["p"])
    assert r["reward"] == 0.0


def test_regression_failure_zeroes_reward() -> None:
    r = compute_reward({"f1": "passed", "p": "failed"}, ["f1"], ["p"])
    assert r["reward"] == 0.0
    assert r["pass_to_pass_failed"] == ["p"]


def test_missing_tests_count_as_failed() -> None:
    r = compute_reward({"f1": "passed"}, ["f1", "f2"], [])
    assert r["reward"] == 0.5
    assert r["fail_to_pass"]["f2"] == "missing"
    r = compute_reward({"f1": "passed"}, ["f1"], ["p"])
    assert r["reward"] == 0.0


def test_skipped_is_not_a_pass() -> None:
    r = compute_reward({"f1": "skipped", "p": "skipped"}, ["f1"], ["p"])
    assert r["reward"] == 0.0


def test_empty_f2p_is_zero() -> None:
    assert compute_reward({}, [], [])["reward"] == 0.0


def test_grade_writes_reward_and_details(tmp_path: Path, junit: Path) -> None:
    f2p = tmp_path / "f2p.json"
    p2p = tmp_path / "p2p.json"
    f2p.write_text('["tests/test_a.py::test_ok", "tests/test_a.py::test_bad[x-1]"]')
    p2p.write_text('["tests/test_a.py::TestK::test_m"]')
    out = tmp_path / "out"
    assert grade(str(junit), str(f2p), str(p2p), "pytest", str(out)) == 0.5
    assert (out / "reward.txt").read_text().strip() == "0.5"
    assert '"fail_to_pass_passed": 1' in (out / "grading.json").read_text()


def test_grade_missing_junit_is_zero(tmp_path: Path) -> None:
    f2p = tmp_path / "f2p.json"
    f2p.write_text('["a"]')
    out = tmp_path / "out"
    assert grade(str(tmp_path / "none.xml"), str(f2p), str(f2p), "pytest", str(out)) == 0.0


def test_grading_crash_is_zero_not_pass(tmp_path: Path, junit: Path) -> None:
    bad = tmp_path / "bad.json"
    bad.write_text("{not json")
    out = tmp_path / "out"
    assert grade(str(junit), str(bad), str(bad), "pytest", str(out)) == 0.0
    assert "error" in (out / "grading.json").read_text()
    assert (out / "reward.txt").read_text().strip() == "0.0"


def test_corrupt_junit_is_zero(tmp_path: Path) -> None:
    j = tmp_path / "j.xml"
    j.write_text("<testsuites><broken")
    lst = tmp_path / "l.json"
    lst.write_text('["a"]')
    assert grade(str(j), str(lst), str(lst), "pytest", str(tmp_path / "o")) == 0.0


def test_cli_summarize(junit: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["summarize", "--junit", str(junit)]) == 0
    assert '"tests/test_a.py::test_ok": "passed"' in capsys.readouterr().out


def test_vitest_scheme(tmp_path: Path) -> None:
    j = tmp_path / "j.xml"
    j.write_text(
        '<testsuites><testsuite><testcase classname="src/a.test.ts" name="x &gt; y"/>'
        "</testsuite></testsuites>"
    )
    assert parse_junit(str(j), "vitest") == {"src/a.test.ts::x > y": "passed"}
