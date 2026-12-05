from taskforge.environment import render_template
from taskforge.report import GATE_NAMES, GATES
from taskforge.variation import similarity, variation_report, words


def fp(i: str, family: str, kind: str, files: list[str], names: list[str]) -> dict:
    return {
        "id": i,
        "title": i,
        "family": family,
        "change_kind": kind,
        "files": files,
        "public_names": names,
        "test_modules": [f"tests/test_{family}.py"],
        "requirement_words": sorted(words(f"the {family} option must reject {i}")),
    }


def test_words_drop_stopwords() -> None:
    assert words("The option MUST reject a value") == {"option", "reject", "value"}


def test_variation_rules_pass_and_fail() -> None:
    a = fp("a", "help", "new-parameter", ["src/core.py"], ["show_x"])
    b = fp("b", "types", "new-class", ["src/types.py"], ["Bytes"])
    c = fp("c", "errors", "new-helper", ["src/exceptions.py"], ["hint"])
    d = fp("d", "dispatch", "opt-in-behaviour", ["src/core.py", "src/decorators.py"], ["alias"])
    report = variation_report([a, b, c, d], [{"a": "a", "b": "b", "is_duplicate": False}])
    assert all(report["rules"].values())
    ab = next(p for p in report["pairs"] if {p["a"], p["b"]} == {"a", "b"})
    assert ab["duplicate_judge"] is False and ab["files"] == 0.0
    assert "shared files: none" in ab["note"]
    assert report["grid"]["help"] == {"new-parameter": ["a"]}
    e = fp("e", "help", "new-parameter", ["src/core.py"], ["show_x"])
    bad = variation_report([a, e])
    assert not bad["rules"]["distinct_families"]
    assert not bad["rules"]["file_jaccard_at_most_0.5"]
    assert not bad["rules"]["no_shared_public_names"]
    assert similarity(a, e)["files"] == 1.0


def _row(state: str = "accepted") -> dict:
    return {
        "id": "t1",
        "title": "Title <b>",
        "family": "help",
        "change_kind": "new-parameter",
        "state": state,
        "reason": None if state == "accepted" else "G8: mutation score 0.5",
        "nop": 0.0,
        "oracle": 1.0,
        "repeats": {"nop": [0.0, 0.0], "oracle": [1.0, 1.0, 1.0]},
        "mutation": 0.9,
        "mutation_counts": "9/10",
        "decoys": [{"requirement": "R1", "score": 0.5, "caught": True}],
        "upstream": "0 pass",
        "upstream_commit": "abc",
        "gates": {g: True for g in GATES},
        "gate_details": {g: "ok" for g in GATES},
        "cost_usd": 1.5,
        "seconds": 100,
        "link": "tasks/click-8.5.1/t1",
        "history": [{"round": 1, "gates": {"G8": False}}, {"round": 2, "gates": {"G8": True}}],
        "rounds": ["round 1 failed G8", "round 2 failed nothing"],
    }


def test_templates_render_and_escape() -> None:
    data = {
        "manifest": {
            "run_id": "r1",
            "repo": "https://github.com/pallets/click",
            "base_ref": "8.5.1",
            "base_commit": "c" * 40,
            "upstream": {"branch": "main", "commit": "u" * 40},
            "cost_usd": 12.345,
        },
        "rows": [_row(), _row("rejected")],
        "accepted": [_row()],
        "funnel": {
            "generated": 16,
            "after_filter": 12,
            "drop_reasons": {},
            "dropped": [{"id": "x", "stage": "filter", "reasons": ["bug fix"]}],
            "attempted": 2,
            "reached_gauntlet": 2,
            "per_gate": {g: 2 for g in GATES},
            "accepted": 1,
            "rejected": [{"id": "t1", "reason": "G8"}],
        },
        "variation": variation_report([]),
        "gates": GATES,
        "gate_names": GATE_NAMES,
        "total_cost": 3.0,
    }
    html = render_template("report.html.j2", trim=True, **data)
    assert "Title &lt;b&gt;" in html and "$12.35" in html
    md = render_template(
        "evidence.md.j2", trim=True, report_path="runs/r1/report/index.html", **data
    )
    assert "| Title <b> | help | new-parameter | 0.0 | 1.0 |" in md
    assert "round 1 failed G8; round 2 failed nothing" in md
    assert "\n\n## Funnel" in md
