"""G8 mutation testing: mutate only the source lines the solution patch adds or changes, run
the hidden feature tests on each mutant, and score the share of mutants killed."""

from __future__ import annotations

import ast
import copy
import difflib
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from unidiff.patch import PatchSet

from taskforge.context import RunContext
from taskforge.gates import GateResult
from taskforge.hashing import read_json, sha256_text
from taskforge.profile import Profile
from taskforge.testrun import run_tests

COMPARE_FLIP: dict[type[ast.cmpop], type[ast.cmpop]] = {
    ast.Eq: ast.NotEq,
    ast.NotEq: ast.Eq,
    ast.Lt: ast.GtE,
    ast.GtE: ast.Lt,
    ast.Gt: ast.LtE,
    ast.LtE: ast.Gt,
    ast.In: ast.NotIn,
    ast.NotIn: ast.In,
    ast.Is: ast.IsNot,
    ast.IsNot: ast.Is,
}
BOUNDARY: dict[type[ast.cmpop], type[ast.cmpop]] = {
    ast.Lt: ast.LtE,
    ast.LtE: ast.Lt,
    ast.Gt: ast.GtE,
    ast.GtE: ast.Gt,
}


@dataclass(frozen=True)
class Mutant:
    id: str
    path: str
    line: int
    operator: str
    description: str
    original: str
    replacement: str
    source: str  # the whole mutated file

    def summary(self) -> dict[str, Any]:
        d = asdict(self)
        d.pop("source")
        return d


def changed_lines(patch: str, profile: Profile) -> dict[str, set[int]]:
    """Added or changed line numbers (in the patched file) of source files in the patch."""
    from taskforge.languages import language_for

    language = language_for(profile)
    out: dict[str, set[int]] = {}
    for pf in PatchSet(patch):
        path = pf.target_file[2:] if pf.target_file.startswith("b/") else pf.target_file
        if pf.is_removed_file or profile.classify_path(path) != "source":
            continue
        if not language.is_source_file(path):
            continue
        lines = {ln.target_line_no for h in pf for ln in h if ln.is_added and ln.target_line_no}
        if lines:
            out[path] = lines
    return out


def _span(source: str, node: ast.AST) -> tuple[int, int]:
    """Character offsets of `node` in `source`."""
    starts = [0]
    for line in source.splitlines(keepends=True):
        starts.append(starts[-1] + len(line))
    lineno, col = node.lineno, node.col_offset  # type: ignore[attr-defined]
    end_lineno, end_col = node.end_lineno, node.end_col_offset  # type: ignore[attr-defined]

    # col offsets are UTF-8 byte offsets; convert per line.
    def offset(ln: int, byte_col: int) -> int:
        line = source[starts[ln - 1] : starts[ln]] if ln < len(starts) else ""
        return starts[ln - 1] + len(line.encode("utf-8")[:byte_col].decode("utf-8", "ignore"))

    return offset(lineno, col), offset(end_lineno, end_col)


def _replace(source: str, node: ast.AST, text: str) -> tuple[str, str]:
    a, b = _span(source, node)
    return source[:a] + text + source[b:], source[a:b]


def _node_mutations(node: ast.AST, operators: set[str]) -> Iterator[tuple[str, str, str]]:
    """(operator, description, replacement text) for expression/statement `node`."""
    if isinstance(node, ast.Compare):
        for i, op in enumerate(node.ops):
            for name, table in (("compare-flip", COMPARE_FLIP), ("boundary-shift", BOUNDARY)):
                new = table.get(type(op))
                if name in operators and new is not None:
                    m = copy.deepcopy(node)
                    m.ops[i] = new()
                    yield name, f"{type(op).__name__} -> {new.__name__}", ast.unparse(m)
    elif isinstance(node, ast.BoolOp) and "boolop-swap" in operators:
        b = copy.deepcopy(node)
        b.op = ast.Or() if isinstance(node.op, ast.And) else ast.And()
        yield "boolop-swap", f"{type(node.op).__name__} -> {type(b.op).__name__}", ast.unparse(b)
    elif isinstance(node, ast.Constant) and "constant-change" in operators:
        v = node.value
        if isinstance(v, bool):
            yield "constant-change", f"{v} -> {not v}", repr(not v)
        elif isinstance(v, int):
            yield "constant-change", f"{v} -> {v + 1}", repr(v + 1)
        elif isinstance(v, float):
            yield "constant-change", f"{v} -> {v + 1.0}", repr(v + 1.0)
        elif isinstance(v, str) and v:
            yield "constant-change", f"{v[:30]!r} -> 'XX{v[:10]}'", repr("XX" + v)


def _test_exprs(node: ast.AST) -> list[ast.expr]:
    if isinstance(node, ast.If | ast.While | ast.IfExp):
        return [node.test]
    if isinstance(node, ast.comprehension):
        return list(node.ifs)
    return []


def generate_mutants(path: str, source: str, lines: set[int], operators: list[str]) -> list[Mutant]:
    """Every mutant of the nodes that start on one of `lines`, deduplicated, compilable."""
    ops = set(operators)
    tree = ast.parse(source)
    found: list[Mutant] = []
    seen: set[str] = {source}

    def add(node: ast.AST, operator: str, desc: str, text: str) -> None:
        mutated, original = _replace(source, node, text)
        if mutated in seen:
            return
        try:
            compile(mutated, path, "exec")
        except SyntaxError:
            return
        seen.add(mutated)
        line = node.lineno  # type: ignore[attr-defined]
        mid = sha256_text(f"{path}:{line}:{operator}:{mutated}")[:10]
        found.append(Mutant(mid, path, line, operator, desc, original, text, mutated))

    docstrings = {
        id(n.body[0].value)
        for n in ast.walk(tree)
        if isinstance(n, ast.Module | ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef)
        and n.body
        and isinstance(n.body[0], ast.Expr)
        and isinstance(n.body[0].value, ast.Constant)
        and isinstance(n.body[0].value.value, str)
    }
    in_fstring = {
        id(part)
        for n in ast.walk(tree)
        if isinstance(n, ast.JoinedStr)
        for part in ast.walk(n)
        if part is not n
    }
    skip = docstrings | in_fstring
    for node in ast.walk(tree):
        line = getattr(node, "lineno", None)
        if line is None or line not in lines or id(node) in skip:
            continue
        for operator, desc, text in _node_mutations(node, ops):
            add(node, operator, desc, text)
        if "negate-condition" in ops:
            for test in _test_exprs(node):
                add(test, "negate-condition", "condition negated", f"not ({ast.unparse(test)})")
        if isinstance(node, ast.Raise) and "drop-raise" in ops:
            add(node, "drop-raise", "raise removed", "pass")
        elif isinstance(node, ast.Return) and node.value is not None and "return-none" in ops:
            if not (isinstance(node.value, ast.Constant) and node.value.value is None):
                add(node, "return-none", "returns None", "return None")
        elif (
            isinstance(node, ast.Expr | ast.Assign | ast.AugAssign | ast.AnnAssign)
            and "delete-statement" in ops
            and id(getattr(node, "value", None)) not in docstrings
            # a bare annotation (`x: int`) does nothing at run time: always equivalent
            and not (isinstance(node, ast.AnnAssign) and node.value is None)
        ):
            add(node, "delete-statement", "statement deleted", "pass")
    found.sort(key=lambda m: (m.path, m.line, m.operator, m.id))
    return found


def select_mutants(mutants: list[Mutant], limit: int) -> list[Mutant]:
    """At most `limit` mutants, spread evenly and deterministically over the list."""
    if len(mutants) <= limit:
        return mutants
    step = len(mutants) / limit
    return [mutants[int(i * step)] for i in range(limit)]


def mutant_patch(path: str, before: str, after: str) -> str:
    diff = difflib.unified_diff(
        before.splitlines(keepends=True),
        after.splitlines(keepends=True),
        fromfile=f"a/{path}",
        tofile=f"b/{path}",
    )
    text = "".join(diff)
    return text if text.endswith("\n") else text + "\n"


def patched_sources(ctx: RunContext, patch: str, paths: list[str], label: str) -> dict[str, str]:
    """Contents of `paths` after applying `patch` to the base commit."""
    from taskforge.repo import apply_patch, checkout_tree, ensure_clone

    profile = ctx.profile
    repo = ensure_clone(profile.repo_url, ctx.repo_dir, profile.base_commit)
    tree = checkout_tree(repo, profile.base_commit, ctx.settings.work_dir / "trees" / label)
    apply_patch(tree, patch)
    return {p: (tree / p).read_text(encoding="utf-8") for p in paths}


def run_mutation(
    ctx: RunContext,
    task_dir: Path,
    task_id: str,
    workers: int = 4,
    progress: Callable[[str], None] | None = None,
) -> GateResult:
    """G8 on a packaged task."""
    profile = ctx.profile
    patch = (task_dir / "solution" / "solution.patch").read_text(encoding="utf-8")
    from taskforge.package import task_test_file

    tests = task_test_file(task_dir, profile).read_text(encoding="utf-8")
    f2p: list[str] = read_json(task_dir / "tests" / "fail_to_pass.json")
    lines = changed_lines(patch, profile)
    sources = patched_sources(ctx, patch, sorted(lines), f"{task_id}-mutation")
    every: list[Mutant] = []
    for path in sorted(lines):
        every += ctx.language.mutants_with(
            ctx, path, sources[path], lines[path], profile.mutation.operators, sources
        )
    chosen = select_mutants(every, profile.mutation.max_mutants)
    feature = profile.test.feature_test_file

    def run_one(m: Mutant) -> dict[str, Any]:
        run = run_tests(
            ctx.executor,
            profile,
            ctx.env_image,
            patches=[patch, mutant_patch(m.path, sources[m.path], m.source)],
            test_files={feature: tests},
            targets=[feature],
            label=f"g8:{task_id}:{m.id}",
        )
        failing = sorted(t for t in f2p if run.results.get(t) != "passed")
        return {**m.summary(), "killed": bool(failing), "failing_tests": failing[:10]}

    with ThreadPoolExecutor(max_workers=workers) as pool:
        records = list(pool.map(run_one, chosen))
    killed = sum(r["killed"] for r in records)
    score = killed / len(records) if records else 0.0
    threshold = profile.mutation.min_score
    ok = bool(records) and score >= threshold
    survivors = [r for r in records if not r["killed"]]
    detail = (
        f"mutation score {score:.2f} ({killed}/{len(records)} killed, "
        f"{len(every)} generated, threshold {threshold})"
    )
    if survivors:
        hints = "\n".join(
            f"- {r['path']}:{r['line']} {r['operator']}: `{r['original'][:80]}` -> "
            f"`{r['replacement'][:80]}` still passes every test"
            for r in survivors[:15]
        )
        detail += "\nSurviving mutants (add tests that tell these apart from the spec):\n" + hints
    if not records:
        detail = "no mutants could be generated from the patch's changed source lines"
    return GateResult(
        "G8",
        ok,
        detail,
        {
            "score": round(score, 4),
            "killed": killed,
            "total": len(records),
            "generated": len(every),
            "threshold": threshold,
            "mutants": records,
        },
    )
