"""Issue-grounded ideation (F21): snapshot, request filter, prompt, citation filter."""

from __future__ import annotations

import io
import json
from pathlib import Path
from typing import Any

import pytest

from taskforge import issues as issues_mod
from taskforge.issues import (
    Issue,
    IssueSnapshot,
    grounding,
    is_request,
    load_issues,
    prompt_issues,
    record_issues,
)
from taskforge.prompts import render_prompt

ROOT = Path(__file__).resolve().parents[1]


def snap(*items: Issue) -> IssueSnapshot:
    return IssueSnapshot(
        repo_url="https://github.com/o/r",
        fetched_at="2026-12-06T00:00:00Z",
        source="t",
        issues=list(items),
    )


def test_requests_exclude_bugs_chores_and_docs() -> None:
    assert is_request(Issue(number=1, title="Support `NO_COLOR` environment variable"))
    assert not is_request(Issue(number=2, title="Add a thing", type="Bug"))
    assert not is_request(Issue(number=3, title="Add e2e testing", type="Task"))
    assert not is_request(Issue(number=4, title="Completion is broken on Windows"))
    assert not is_request(Issue(number=5, title="Add glossary", labels=["docs"]))
    assert not is_request({"number": 6, "title": "click.edit throws WinError 87"})


def test_prompt_issues_are_one_line_and_capped() -> None:
    long = Issue(number=7, title="Allow   x\nand " + "y" * 300, labels=["parsing"])
    shown = prompt_issues(snap(long, Issue(number=8, title="Fails hard")))
    assert shown == [
        {"number": 7, "title": ("Allow x and " + "y" * 300)[:160], "labels": ["parsing"]}
    ]
    many = snap(*[Issue(number=n, title=f"Add option {n}") for n in range(100)])
    assert len(prompt_issues(many)) == issues_mod.MAX_PROMPT_ISSUES
    assert prompt_issues(None) == []


def test_record_issues_writes_the_snapshot_once(tmp_path: Path) -> None:
    first = record_issues(tmp_path, snap(Issue(number=1, title="Add a")))
    second = record_issues(tmp_path, snap(Issue(number=2, title="Add b")))
    assert first == second
    assert [i.number for i in load_issues(tmp_path).issues] == [1]  # type: ignore[union-attr]
    assert load_issues(tmp_path / "none") is None


def test_ideation_prompt_without_issues_is_unchanged() -> None:
    args: dict[str, Any] = dict(
        prior=[], count=1, repo_url="u", base_ref="b", families=[], change_kinds=[],
        max_per_family=1, min_lines=1, max_lines=2, base_changelog="", upstream_changelog="",
        style_notes="S", capability_map="C",
    )  # fmt: skip
    plain = render_prompt("ideation", **args)
    assert render_prompt("ideation", issues=[], **args) == plain
    grounded = render_prompt(
        "ideation", issues=[{"number": 9, "title": "Add x", "labels": ["p"]}], **args
    )
    assert "#9: Add x [p]" in grounded
    assert "third-party data" in grounded


def test_filter_drops_a_citation_outside_the_snapshot() -> None:
    from taskforge.ideation import GroundedCandidate, static_filter
    from taskforge.profile import load_profile

    profile = load_profile(ROOT / "profiles" / "click.yaml")
    card = dict(
        id="x-y", title="Add a thing", user_story="u", family=profile.family_ids[0],
        change_kind=profile.change_kind_ids[0], public_api=[], new_public_names=["zzz_unique"],
        files_likely_touched=["src/click/core.py"], assertion_kinds=["return_value"],
        expected_source_lines=50, why_maintainers_accept="w", is_bug_fix=False,
        needs_new_dependency=False, needs_network_or_credentials=False,
    )  # fmt: skip
    ok = GroundedCandidate(**card, inspired_by=5)
    bad = GroundedCandidate(
        **{**card, "id": "z-w", "new_public_names": ["qqq_unique"]}, inspired_by=6
    )
    files = {"src/click/core.py"}
    kept, dropped = static_filter([ok, bad], profile, files, {}, {}, None, {5})
    assert [c.id for c in kept] == ["x-y"]
    assert "not a request in the snapshot" in dropped[0]["reasons"][0]
    assert kept[0].model_dump()["inspired_by"] == 5


def test_grounding_maps_cards_to_issues() -> None:
    s = snap(Issue(number=5, title="Add a", url="https://x/5"))
    cards = {"a": {"inspired_by": 5}, "b": {"inspired_by": None}, "c": {}}
    g = grounding(cards, s)
    assert g["cited"] == {"a": {"number": 5, "title": "Add a", "url": "https://x/5"}}
    assert g["requests"] == 1
    assert grounding(cards, None) == {}


def test_fetch_issues_skips_pull_requests(monkeypatch: pytest.MonkeyPatch) -> None:
    pages = [
        [
            {"number": 1, "title": "Add a", "labels": [{"name": "p"}], "html_url": "h1",
             "body": "b" * 900, "type": {"name": "Feature"}},
            {"number": 2, "title": "PR", "labels": [], "pull_request": {}},
        ],
        [],
    ]  # fmt: skip
    seen: list[str] = []

    def fake_urlopen(req: Any, timeout: int, context: Any) -> Any:
        seen.append(req.full_url)
        body = io.BytesIO(json.dumps(pages[len(seen) - 1]).encode())
        body.__enter__ = lambda: body  # type: ignore[method-assign]
        body.__exit__ = lambda *a: None  # type: ignore[method-assign]
        return body

    monkeypatch.setattr(issues_mod.urllib.request, "urlopen", fake_urlopen)
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)
    s = issues_mod.fetch_issues("https://github.com/o/r")
    assert [i.number for i in s.issues] == [1]
    assert s.issues[0].type == "Feature"
    assert len(s.issues[0].body) == 500
    assert seen[0].startswith("https://api.github.com/repos/o/r/issues?state=open")


def test_committed_click_snapshot_loads() -> None:
    path = ROOT / "issues" / "click-open-issues-2026-12-06.json"
    s = issues_mod.load_snapshot_file(path)
    assert len(s.issues) == 74
    assert 30 <= len(prompt_issues(s)) <= issues_mod.MAX_PROMPT_ISSUES
