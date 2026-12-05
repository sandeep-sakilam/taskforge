"""Task grader. This file is copied verbatim into every task as `tests/grade.py`.

It must stay standalone: Python standard library only, no TaskForge imports.

Reward rule (organiser guide):
- if any pass-to-pass (regression) test failed, the reward is 0.0;
- otherwise, if every fail-to-pass (feature) test passed, the reward is 1.0;
- otherwise, the reward is the share of fail-to-pass tests that passed.
A listed test that did not run counts as failed. Only an outcome of "passed" counts as a pass.

Usage inside the task container:
    python3 grade.py grade --junit J --f2p F --p2p P --scheme pytest --out-dir /logs/verifier
    python3 grade.py summarize --junit J --scheme pytest     (prints {test id: outcome} as JSON)
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import xml.etree.ElementTree as ET
from typing import Any

OUTCOME_RANK = {"passed": 0, "skipped": 1, "failed": 2, "error": 3}


def _testcase_id(case: ET.Element, scheme: str) -> str | None:
    name = case.get("name", "")
    classname = case.get("classname", "")
    if scheme == "pytest":
        # xunit1 junit_family records the file; the classname is the dotted module path
        # followed by any class names.
        file_attr = case.get("file")
        if not file_attr:
            return None
        module = file_attr[:-3] if file_attr.endswith(".py") else file_attr
        dotted = module.replace("/", ".")
        if classname == dotted:
            parts: list[str] = []
        elif classname.startswith(dotted + "."):
            parts = classname[len(dotted) + 1 :].split(".")
        else:
            return None
        return "::".join([file_attr, *parts, name])
    if scheme == "vitest":
        return f"{classname}::{name}" if classname else None
    raise ValueError(f"unknown scheme {scheme!r}")


def _outcome(case: ET.Element) -> str:
    worst = "passed"
    for child in case:
        tag = child.tag
        if tag == "error":
            found = "error"
        elif tag == "failure":
            found = "failed"
        elif tag == "skipped":
            found = "skipped"
        else:
            continue
        if OUTCOME_RANK[found] > OUTCOME_RANK[worst]:
            worst = found
    return worst


def parse_junit(path: str, scheme: str) -> dict[str, str]:
    """Map each test id in a JUnit XML report to passed/failed/error/skipped."""
    results: dict[str, str] = {}
    root = ET.parse(path).getroot()
    for case in root.iter("testcase"):
        test_id = _testcase_id(case, scheme)
        if test_id is None:
            continue
        outcome = _outcome(case)
        previous = results.get(test_id)
        if previous is None or OUTCOME_RANK[outcome] > OUTCOME_RANK[previous]:
            results[test_id] = outcome
    return results


def compute_reward(
    results: dict[str, str], fail_to_pass: list[str], pass_to_pass: list[str]
) -> dict[str, Any]:
    """Apply the organiser reward rule and return the reward with per-test details."""
    f2p = {t: results.get(t, "missing") for t in fail_to_pass}
    p2p = {t: results.get(t, "missing") for t in pass_to_pass}
    f2p_passed = sum(1 for o in f2p.values() if o == "passed")
    p2p_failed = sorted(t for t, o in p2p.items() if o != "passed")
    if p2p_failed or not f2p:
        reward = 0.0
    elif f2p_passed == len(f2p):
        reward = 1.0
    else:
        reward = f2p_passed / len(f2p)
    return {
        "reward": reward,
        "fail_to_pass": f2p,
        "fail_to_pass_passed": f2p_passed,
        "fail_to_pass_total": len(f2p),
        "pass_to_pass_failed": p2p_failed,
        "pass_to_pass_failed_count": len(p2p_failed),
        "pass_to_pass_total": len(p2p),
    }


def _load_list(path: str) -> list[str]:
    with open(path, encoding="utf-8") as fh:
        value = json.load(fh)
    if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
        raise ValueError(f"{path} must hold a JSON list of test ids")
    return value


def _write(out_dir: str, reward: float, details: dict[str, Any]) -> None:
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, "grading.json"), "w", encoding="utf-8") as fh:
        json.dump(details, fh, indent=2, sort_keys=True)
    with open(os.path.join(out_dir, "reward.txt"), "w", encoding="utf-8") as fh:
        fh.write(f"{reward}\n")


def grade(junit: str, f2p_path: str, p2p_path: str, scheme: str, out_dir: str) -> float:
    """Grade a run. Any error while grading yields reward 0.0, never a pass."""
    try:
        fail_to_pass = _load_list(f2p_path)
        pass_to_pass = _load_list(p2p_path)
        results = parse_junit(junit, scheme) if os.path.isfile(junit) else {}
        details = compute_reward(results, fail_to_pass, pass_to_pass)
        details["junit_found"] = os.path.isfile(junit)
        details["error"] = None
    except Exception as exc:  # a crash in grading must never look like a pass
        details = {"reward": 0.0, "error": f"{type(exc).__name__}: {exc}"}
    reward = float(details["reward"])
    _write(out_dir, reward, details)
    return reward


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="cmd", required=True)
    g = sub.add_parser("grade")
    g.add_argument("--junit", required=True)
    g.add_argument("--f2p", required=True)
    g.add_argument("--p2p", required=True)
    g.add_argument("--scheme", default="pytest")
    g.add_argument("--out-dir", required=True)
    s = sub.add_parser("summarize")
    s.add_argument("--junit", required=True)
    s.add_argument("--scheme", default="pytest")
    args = parser.parse_args(argv)
    if args.cmd == "grade":
        reward = grade(args.junit, args.f2p, args.p2p, args.scheme, args.out_dir)
        print(f"reward: {reward}")
        return 0
    results = parse_junit(args.junit, args.scheme) if os.path.isfile(args.junit) else {}
    json.dump(results, sys.stdout, sort_keys=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
