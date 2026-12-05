from taskforge.adversarial import (
    Edit,
    apply_edits,
    leak_findings,
    pick_requirements,
    used_public_names,
    windows,
)

TESTS = '''import click
from click.testing import CliRunner
from click import Option as Opt


def test_a():
    """Requirements: R1, R2."""
    click.Context.reject_repeated_options
    click.core.Context


def test_b():
    """Requirements: R2."""


def test_c():
    """Requirements: R3."""
'''


def test_used_public_names() -> None:
    names = used_public_names(TESTS, "click")
    assert names >= {
        "click.testing.CliRunner",
        "click.Option",
        "click.Context.reject_repeated_options",
        "click.core.Context",
    }


def test_pick_requirements_prefers_tested_and_keeps_order() -> None:
    assert pick_requirements(TESTS, ["R1", "R2", "R3"], 3) == ["R1", "R2", "R3"]
    picked = pick_requirements(TESTS, ["R1", "R2", "R3", "R4", "R5"], 3)
    assert len(picked) == 3 and picked[0] in ("R1", "R2")
    assert picked == sorted(picked, key=lambda r: int(r[1:]))


def test_apply_edits_rules() -> None:
    files = {"a.py": "x = 1\ny = 1\n"}
    ok, err = apply_edits(files, [Edit(path="a.py", old="x = 1", new="x = 2")])
    assert err is None and ok["a.py"] == "x = 2\ny = 1\n"
    assert "2 times" in apply_edits(files, [Edit(path="a.py", old="= 1", new="= 2")])[1]
    assert "not a file" in apply_edits(files, [Edit(path="b.py", old="x", new="y")])[1]
    assert "compiles" in apply_edits(files, [Edit(path="a.py", old="x = 1", new="x = (")])[1]
    assert "nothing" in apply_edits(files, [Edit(path="a.py", old="x = 1", new="x = 1")])[1]


def test_windows_marks_gaps() -> None:
    text = "\n".join(f"line{i}" for i in range(1, 101))
    out = windows(text, {10, 90}, margin=2)
    assert out.splitlines() == [
        "line8",
        "line9",
        "line10",
        "line11",
        "line12",
        "...",
        "line88",
        "line89",
        "line90",
        "line91",
        "line92",
    ]


def test_leak_findings() -> None:
    long_line = 'raise click.UsageError("Option given more than once and that is not allowed here")'
    patch = f"    {long_line}\n"
    clean = "# Title\n\nGiving an option twice is rejected with a usage error.\n"
    assert leak_findings(clean, patch, TESTS) == []
    leaky = clean + long_line + "\nSee test_a for details.\n"
    found = leak_findings(leaky, patch, TESTS)
    assert any("line shared with the patch" in f for f in found)
    assert any("test name test_a" in f for f in found)


def test_example_blocks_may_appear_in_tests_but_not_patch_code() -> None:
    example = 'result = runner.invoke(cli, ["--level", "1", "--level", "2", "--other"])'
    tests = TESTS + f'\n\ndef test_d():\n    """Requirements: R3."""\n    {example}\n'
    instruction = f"# T\n\n```python\n{example}\n```\n"
    assert leak_findings(instruction, "", tests, [example]) == []
    assert leak_findings(instruction, "", tests, []) != []
    # The patch reusing the spec's example (e.g. in a docstring) is not a leak either...
    assert leak_findings(instruction, example, tests, [example]) == []
    # ...but text that entered the instruction later (a clarification) is checked.
    assert leak_findings(instruction, example, tests, []) != []


def test_added_text_filters_paths() -> None:
    from taskforge.adversarial import added_text

    patch = "+++ b/src/a.py\n+code\n+++ b/docs/x.rst\n+prose\n"
    assert added_text(patch, lambda p: p.startswith("src/")) == "code"
