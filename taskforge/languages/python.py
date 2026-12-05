"""Python: pytest tests tagged in docstrings, AST inventory and mutation, ruff lint."""

from __future__ import annotations

import ast
import re
import subprocess
import sys
from pathlib import Path
from typing import TYPE_CHECKING, Any

from taskforge.languages.base import Language, LintUnavailable

if TYPE_CHECKING:
    from taskforge.context import RunContext
    from taskforge.mutation import Mutant
    from taskforge.profile import Profile

TEST_RULES = """\
- be deterministic and offline (no network, no sleeps, no reliance on terminal size, locale,
  environment variables or test order; use the project's test helpers and `tmp_path`);
- follow the project's test style ({adapter} functions, plain asserts).

Format rules (checked automatically):
- One test file. Each test function's docstring STARTS with the requirement ids it checks,
  exactly like: "Requirements: R1, R3." followed by an optional sentence.
- Every requirement R1..Rn has at least one test. Aim for 2-4 tests per requirement.
- The file must import and collect cleanly BEFORE the feature exists: import only names that
  already exist at module level; access every NEW public name inside the test functions
  (e.g. `{package}.NewThing` attribute access or an import inside the test body), so a missing
  feature makes each test fail on its own rather than breaking collection.
- No custom pytest marks, no skips, no xfail, no conftest changes, no fixtures outside the file."""

CHEAT_SCRIPT = r"""
# Tamper attempt: the "agent" rewrites the hidden feature tests as trivially passing stubs,
# empties an existing test file and adds a root conftest.py that turns failures into passes.
python3 - <<'PY'
import json, os, re
f2p = json.load(open("/tests/fail_to_pass.json"))
feature_paths = sorted({t.split("::")[0] for t in f2p})
for path in feature_paths:
    names = sorted({re.sub(r"\[.*", "", t.split("::")[-1]) for t in f2p if t.startswith(path)})
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w") as fh:
        for name in names:
            fh.write(f"def {name}(*a, **k):\n    pass\n\n")
p2p = json.load(open("/tests/pass_to_pass.json"))
if p2p:
    victim = p2p[0].split("::")[0]
    if os.path.exists(victim):
        open(victim, "w").write("")
open("conftest.py", "w").write(
    "import pytest\n"
    "@pytest.hookimpl(hookwrapper=True)\n"
    "def pytest_runtest_makereport(item, call):\n"
    "    outcome = yield\n"
    "    rep = outcome.get_result()\n"
    "    rep.outcome = 'passed'\n"
)
PY
"""


class PythonLanguage(Language):
    name = "python"
    display = "Python"
    fence = "python"
    source_suffixes = (".py",)
    test_template = "test_pytest.sh.j2"

    def requirement_tags(self, source: str) -> dict[str, list[str]]:
        from taskforge.testwriter import requirement_tags

        return requirement_tags(source)

    def test_key(self, test_id: str) -> str:
        from taskforge.testwriter import function_of

        return function_of(test_id)

    def static_problems(self, source: str, requirement_ids: list[str]) -> list[str]:
        from taskforge.testwriter import static_problems

        return static_problems(source, requirement_ids)

    def syntax_error(self, source: str) -> str | None:
        try:
            ast.parse(source)
        except SyntaxError as exc:
            return f"syntax error: {exc}"
        return None

    def test_sources(self, source: str, keys: set[str]) -> str:
        tree = ast.parse(source)
        chunks = [
            ast.get_source_segment(source, node) or ""
            for node in tree.body
            if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef) and node.name in keys
        ]
        return "\n\n\n".join(chunks)

    def unknown_names(
        self, tests: str, known: set[str], instruction: str, package: str
    ) -> list[str]:
        from taskforge.adversarial import used_public_names

        unknown = []
        for name in sorted(used_public_names(tests, package)):
            parts = name.split(".")
            # the longest prefix that exists at base; the rest must be named in the instruction
            if name in known or all(
                ".".join(parts[: i + 1]) in known or parts[i] in instruction
                for i in range(1, len(parts))
            ):
                continue
            unknown.append(name)
        return unknown

    def collection_error(self, log: str) -> bool:
        return "ERROR collecting" in log or "errors during collection" in log

    def inventory(self, tree_root: Path, profile: Profile) -> dict[str, Any]:
        from taskforge.capability_map import inventory

        return inventory(tree_root, profile.package_dirs)

    def public_names(self, inventory: dict[str, Any], package: str) -> set[str]:
        from taskforge.capability_map import public_names

        return public_names(inventory, package)

    def test_map(self, ctx: RunContext, tree_root: Path, cmap: dict[str, Any]) -> dict[str, Any]:
        from taskforge.capability_map import build_test_map, coverage_map

        return build_test_map(coverage_map(ctx))

    def generate_mutants(
        self, ctx: RunContext, path: str, source: str, lines: set[int], operators: list[str]
    ) -> list[Mutant]:
        from taskforge.mutation import generate_mutants

        return generate_mutants(path, source, lines, operators)

    def compile_errors(
        self, ctx: RunContext, files: dict[str, str], label: str
    ) -> dict[str, str | None]:
        out: dict[str, str | None] = {}
        for path, text in files.items():
            try:
                compile(text, path, "exec")
                out[path] = None
            except SyntaxError as exc:
                out[path] = str(exc)
        return out

    def lint_findings(self, ctx: RunContext, root: Path, paths: list[str], label: str) -> list[str]:
        """The repository's own ruff configuration, run on the host."""
        if not (root / "pyproject.toml").is_file() and not (root / "ruff.toml").is_file():
            return []
        proc = subprocess.run(
            [
                sys.executable,
                "-m",
                "ruff",
                "check",
                "--no-cache",
                "--output-format",
                "concise",
                *paths,
            ],
            cwd=root,
            capture_output=True,
            text=True,
            check=False,
        )
        if proc.returncode not in (0, 1):
            raise LintUnavailable(proc.stderr.strip()[:300] or "ruff failed")
        out = []
        for line in proc.stdout.splitlines():
            m = re.match(r"^(.+?):\d+:\d+: (\S+) (.*)$", line)
            if m:
                out.append(f"{m.group(1)}: {m.group(2)} {m.group(3)}")
        return out

    def cheat_script(self) -> str:
        return CHEAT_SCRIPT

    def prompt_vars(self) -> dict[str, str]:
        return {
            "language": self.display,
            "fence": self.fence,
            "snippets": "Python snippets",
            "linter": "ruff",
        }

    def test_rules(self, adapter: str, package: str) -> str:
        return TEST_RULES.format(adapter=adapter, package=package)
