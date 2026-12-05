from pathlib import Path
from typing import Any

from taskforge.ideation import (
    Candidate,
    existing_names,
    jaccard,
    pair_ok,
    rank_reserves,
    select_diverse,
    static_filter,
)
from taskforge.profile import load_profile

ROOT = Path(__file__).resolve().parent.parent
PROFILE = load_profile(ROOT / "profiles" / "click.yaml")


def card(**kw: Any) -> Candidate:
    base: dict[str, Any] = {
        "id": "x",
        "title": "Add a thing",
        "user_story": "As a user...",
        "family": "help-usage",
        "change_kind": "new-parameter",
        "public_api": [],
        "new_public_names": ["zz_unique_name"],
        "files_likely_touched": ["src/click/core.py", "CHANGES.md"],
        "assertion_kinds": ["output_text"],
        "expected_source_lines": 60,
        "why_maintainers_accept": "useful",
        "is_bug_fix": False,
        "needs_new_dependency": False,
        "needs_network_or_credentials": False,
    }
    base.update(kw)
    return Candidate(**base)


BASE_FILES = {"src/click/core.py", "src/click/types.py"}
BASE_SRC = {"src/click/core.py": "class Command:\n    def make_context(self, info_name): ..."}
UP_SRC = {"src/click/core.py": "def brand_new_upstream_helper(x):\n    pass\n"}


def test_existing_names_matches_definitions_not_prose() -> None:
    src = {"a.py": "def foo_bar(x):\n    '''mentions baz_qux in prose'''\n", "b.py": "y = 1"}
    assert existing_names(["foo_bar", "baz_qux"], src) == {"foo_bar": ["a.py"]}
    assert existing_names(["make_context"], BASE_SRC) == {"make_context": ["src/click/core.py"]}


def test_static_filter_reasons() -> None:
    cands = [
        card(id="ok"),
        card(id="bug", is_bug_fix=True),
        card(id="dep", needs_new_dependency=True),
        card(id="net", needs_network_or_credentials=True),
        card(id="big", expected_source_lines=900),
        card(id="tiny", expected_source_lines=1),
        card(id="fam", family="nope"),
        card(id="nofile", files_likely_touched=["src/click/missing.py"]),
        card(id="exists", new_public_names=["make_context"]),
        card(id="upstream", new_public_names=["brand_new_upstream_helper"]),
        card(id="ok"),
    ]
    kept, dropped = static_filter(cands, PROFILE, BASE_FILES, BASE_SRC, UP_SRC)
    assert [c.id for c in kept] == ["ok"]
    reasons = {d["id"]: " ".join(d["reasons"]) for d in dropped}
    assert "bug fix" in reasons["bug"]
    assert "dependency" in reasons["dep"]
    assert "network" in reasons["net"]
    assert "too large" in reasons["big"]
    assert "too small" in reasons["tiny"]
    assert "unknown family" in reasons["fam"]
    assert "do not exist" in reasons["nofile"]
    assert "base commit" in reasons["exists"]
    assert "upstream" in reasons["upstream"]
    assert "duplicate id" in reasons["ok"]


def fp(family: str, kind: str, files: list[str], names: list[str]) -> dict[str, Any]:
    return {
        "family": family,
        "change_kind": kind,
        "files": files,
        "public_names": names,
        "test_modules": files,
        "assertion_kinds": ["output_text"],
    }


def test_pair_rules() -> None:
    a = fp("f1", "k1", ["a.py"], ["n1"])
    assert not pair_ok(a, fp("f1", "k2", ["b.py"], ["n2"]))  # same family
    assert not pair_ok(a, fp("f2", "k2", ["a.py"], ["n2"]))  # jaccard 1.0
    assert not pair_ok(a, fp("f2", "k2", ["b.py"], ["n1"]))  # shared name
    assert pair_ok(a, fp("f2", "k2", ["a.py", "b.py"], ["n2"]))  # jaccard 0.5 allowed
    assert jaccard([], []) == 0.0


def test_select_diverse_respects_rules_and_veto() -> None:
    fps = {
        "a": fp("f1", "k1", ["a.py"], ["na"]),
        "b": fp("f2", "k2", ["b.py"], ["nb"]),
        "c": fp("f3", "k3", ["c.py"], ["nc"]),
        "d": fp("f4", "k4", ["d.py"], ["nd"]),
        "e": fp("f5", "k1", ["e.py"], ["ne"]),
        "e2": fp("f5", "k2", ["e.py", "a.py"], ["ne2"]),
        "dup": fp("f1", "k1", ["a.py"], ["nx"]),
    }
    chosen = select_diverse(fps)
    assert chosen is not None and len(chosen) == 5
    assert len({fps[i]["family"] for i in chosen}) == 5
    assert len({fps[i]["change_kind"] for i in chosen}) >= 4
    vetoed = {frozenset(("a", "b"))}
    chosen2 = select_diverse(fps, vetoed=vetoed)
    assert chosen2 is not None
    assert not {"a", "b"} <= set(chosen2)
    reserves = rank_reserves(fps, chosen)
    assert set(reserves) == set(fps) - set(chosen)


def test_select_diverse_none_when_impossible() -> None:
    fps = {str(i): fp("same", f"k{i}", [f"{i}.py"], [f"n{i}"]) for i in range(6)}
    assert select_diverse(fps) is None
