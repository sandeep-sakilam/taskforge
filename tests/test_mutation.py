import subprocess
from pathlib import Path

from taskforge.mutation import (
    changed_lines,
    generate_mutants,
    mutant_patch,
    select_mutants,
)
from taskforge.profile import load_profile
from tests.fixture_task import make_fixture_run, reference_patch

ALL = [
    "compare-flip",
    "boolop-swap",
    "constant-change",
    "boundary-shift",
    "negate-condition",
    "delete-statement",
    "drop-raise",
    "return-none",
]

SRC = '''def f(x: int, flag: bool = True) -> int:
    """Docstring stays."""
    if x < 0 and flag:
        raise ValueError("negative")
    total = x + 1
    log(f"value {x}")
    return total
'''


def _by_op(mutants):
    out = {}
    for m in mutants:
        out.setdefault(m.operator, []).append(m)
    return out


def test_every_operator_on_changed_lines_only() -> None:
    mutants = generate_mutants("m.py", SRC, {3, 4, 5, 6, 7}, ALL)
    ops = _by_op(mutants)
    assert set(ops) == set(ALL)
    texts = {m.operator: m.source for m in mutants}
    assert "if x >= 0 and flag:" in texts["compare-flip"]
    assert "if x <= 0 and flag:" in texts["boundary-shift"]
    assert "if x < 0 or flag:" in texts["boolop-swap"]
    assert "if not (x < 0 and flag):" in texts["negate-condition"]
    assert "        pass\n" in texts["drop-raise"]
    assert "    return None\n" in texts["return-none"]
    # Docstrings and f-string parts are never mutated; every mutant compiles.
    for m in mutants:
        assert '"""Docstring stays."""' in m.source
        assert 'log(f"value {x}")' in m.source or m.operator == "delete-statement"
        compile(m.source, "m.py", "exec")
    # Only line-3..7 nodes: the default `True` on line 1 is untouched.
    assert all(m.line >= 3 for m in mutants)


def test_unchanged_lines_give_no_mutants() -> None:
    assert generate_mutants("m.py", SRC, {2}, ALL) == []


def test_mutant_ids_are_stable_and_unique() -> None:
    a = generate_mutants("m.py", SRC, {3, 4, 5, 6, 7}, ALL)
    b = generate_mutants("m.py", SRC, {3, 4, 5, 6, 7}, ALL)
    assert [m.id for m in a] == [m.id for m in b]
    assert len({m.id for m in a}) == len(a)


def test_select_mutants_spreads_evenly() -> None:
    mutants = generate_mutants("m.py", SRC, {3, 4, 5, 6, 7}, ALL)
    chosen = select_mutants(mutants, 3)
    assert len(chosen) == 3 and chosen[0] is mutants[0]
    assert select_mutants(mutants, 100) == mutants


def test_changed_lines_and_mutant_patch_apply(tmp_path: Path) -> None:
    profile_path, _run, repo = make_fixture_run(tmp_path)
    profile = load_profile(profile_path)
    patch = reference_patch(repo)
    lines = changed_lines(patch, profile)
    assert set(lines) == {"src/minirepo/__init__.py", "src/minirepo/text.py"}
    subprocess.run(["git", "apply", "-"], input=patch, text=True, cwd=repo, check=True)
    path = "src/minirepo/text.py"
    before = (repo / path).read_text()
    mutants = generate_mutants(path, before, lines[path], profile.mutation.operators)
    assert {m.operator for m in mutants} >= {"compare-flip", "drop-raise", "return-none"}
    diff = mutant_patch(path, before, mutants[0].source)
    subprocess.run(["git", "apply", "--check", "-"], input=diff, text=True, cwd=repo, check=True)


def test_bare_annotations_are_not_deleted() -> None:
    src = "class C:\n    x: int\n    y: int = 1\n"
    ops = [m.original for m in generate_mutants("c.py", src, {2, 3}, ["delete-statement"])]
    assert ops == ["y: int = 1"]
