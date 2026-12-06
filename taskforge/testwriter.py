"""Blind test writer: hidden feature tests from the spec only.

Blindness is enforced in code: `build_context` takes the spec and the run context and reads
the repository only through a base-commit worktree. It has no parameter for, and no path to,
the implementation (a unit test checks this). Its only test-running tool runs the tests
against the base commit, where the feature does not exist.
"""

from __future__ import annotations

import ast
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from pydantic import BaseModel

from taskforge.agent import Tool, ToolError, TreeTools, run_agent
from taskforge.capability_map import load_capability_map, render_excerpt
from taskforge.context import RunContext
from taskforge.hashing import write_json
from taskforge.profile import Profile
from taskforge.prompts import render_prompt
from taskforge.repo import checkout_tree, ensure_clone
from taskforge.spec import FeatureSpec, relevant_modules, render_instruction, spec_dir
from taskforge.testrun import run_tests

REQ_LINE = re.compile(r"^\s*Requirements?:\s*((?:R\d+)(?:\s*,\s*R\d+)*)\s*\.?", re.I)
FORBIDDEN_MARKS = ("skip", "skipif", "xfail")


class TestFileSummary(BaseModel):
    summary: str


def requirement_tags(source: str) -> dict[str, list[str]]:
    """Map each test function name to the requirement ids in its docstring."""
    tree = ast.parse(source)
    tags: dict[str, list[str]] = {}
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name.startswith(
            "test"
        ):
            doc = ast.get_docstring(node) or ""
            match = REQ_LINE.match(doc)
            ids = [r.strip().upper() for r in match.group(1).split(",")] if match else []
            tags[node.name] = ids
    return tags


def function_of(test_id: str) -> str:
    """'tests/x.py::TestA::test_b[p]' -> 'test_b'."""
    return test_id.split("::")[-1].split("[", 1)[0]


def static_problems(source: str, requirement_ids: list[str]) -> list[str]:
    """Format rules a test file must meet before it is accepted."""
    try:
        tags = requirement_tags(source)
    except SyntaxError as exc:
        return [f"syntax error: {exc}"]
    problems: list[str] = []
    if not tags:
        problems.append("no test functions found")
    for name, ids in sorted(tags.items()):
        if not ids:
            problems.append(f"{name}: docstring must start with 'Requirements: R<n>[, R<m>].'")
        unknown = sorted(set(ids) - set(requirement_ids))
        if unknown:
            problems.append(f"{name}: unknown requirement ids {unknown}")
    covered = {r for ids in tags.values() for r in ids}
    missing = [r for r in requirement_ids if r not in covered]
    if missing:
        problems.append(f"requirements with no test: {missing}")
    for mark in FORBIDDEN_MARKS:
        if re.search(rf"pytest\.mark\.{mark}\b|pytest\.{mark}\(", source):
            problems.append(f"pytest {mark} is not allowed")
    if re.search(r"pytest\.mark\.(?!parametrize\b)\w+", source):
        problems.append("only pytest.mark.parametrize is allowed (custom marks warn as errors)")
    return problems


@dataclass
class TestWriterState:
    ctx: RunContext
    spec: FeatureSpec
    test_path: str
    content: str = ""
    base_runs: list[dict[str, Any]] = field(default_factory=list)

    def write_test_file(self, args: dict[str, Any]) -> str:
        content = str(args.get("content", ""))
        language = self.ctx.language
        error = language.syntax_error(content)
        if error is not None:
            raise ToolError(error)
        self.content = content
        problems = language.static_problems(content, self.spec.requirement_ids)
        note = "\nformat problems to fix:\n- " + "\n- ".join(problems) if problems else ""
        return f"saved {self.test_path} ({len(content.splitlines())} lines){note}"

    def run_at_base(self, _args: dict[str, Any]) -> str:
        if not self.content:
            raise ToolError("write the test file first")
        run = run_tests(
            self.ctx.executor,
            self.ctx.profile,
            self.ctx.env_image,
            test_files={self.test_path: self.content},
            targets=[self.test_path],
            label=f"testwriter:{self.spec.id}:base",
            timeout_sec=600,
        )
        self.base_runs.append(run.results)
        lines = [f"{o:8s} {t}" for t, o in sorted(run.results.items())]
        load_error = self.ctx.language.collection_error(run.log)
        collected = "collection error!" if load_error else "collected cleanly"
        if load_error and not self.ctx.language.tests_load_at_base:
            collected = (
                "the test file does not compile at the base commit, which is expected when it "
                "uses names the feature adds: check that every compiler error below is about "
                "a new name from the instruction, not a mistake in the tests"
            )
        passed = [t for t, o in run.results.items() if o == "passed"]
        warn = f"\nWARNING: {len(passed)} tests pass without the feature." if passed else ""
        return (
            f"{collected}; {len(run.results)} tests{warn}\n"
            + "\n".join(lines)
            + "\n\nlog tail:\n"
            + run.log[-5000:]
        )

    def tools(self) -> list[Tool]:
        obj = {"type": "object", "additionalProperties": False}
        return [
            Tool(
                "write_test_file",
                f"Write (replace) the whole hidden test file {self.test_path}.",
                {**obj, "properties": {"content": {"type": "string"}}, "required": ["content"]},
                self.write_test_file,
            ),
            Tool(
                "run_at_base",
                "Run your test file against the base commit (feature missing). Every test "
                "should fail and the file must collect without errors.",
                {**obj, "properties": {}, "required": []},
                self.run_at_base,
            ),
        ]


def build_context(
    ctx: RunContext, spec: FeatureSpec, feedback: str | None = None
) -> tuple[str, str, list[Tool], TestWriterState]:
    """System prompt, task prompt and tools for the test writer.

    Inputs are the spec, the capability map, the profile and a base-commit worktree only.
    There is deliberately no way to pass the implementation in.
    """
    profile = ctx.profile
    repo = ensure_clone(profile.repo_url, ctx.repo_dir, profile.base_commit)
    tree = checkout_tree(
        repo, profile.base_commit, ctx.settings.work_dir / "trees" / f"{spec.id}-tests-base"
    )
    cmap = load_capability_map(ctx.run_dir)
    files = [
        e["path"]
        for m, e in cmap["modules"].items()
        if m in {a.importable_from for a in spec.public_api}
    ]
    excerpt = render_excerpt(cmap, modules=relevant_modules(cmap, files), max_chars=20_000)
    test_path = profile.test.feature_test_file
    state = TestWriterState(ctx, spec, test_path)
    system = render_prompt(
        "test_writer_system",
        repo_url=profile.repo_url,
        test_rules=ctx.language.test_rules(profile.test.adapter, profile.public_package),
    )
    task = render_prompt(
        "test_writer",
        repo_url=profile.repo_url,
        base_ref=profile.base_ref,
        test_path=test_path,
        instruction=render_instruction(spec),
        style_notes=profile.style_notes,
        capability_map=excerpt,
        feedback=feedback,
    )
    return system, task, [*TreeTools(tree).tools(), *state.tools()], state


def write_tests(
    ctx: RunContext,
    spec: FeatureSpec,
    attempt: int = 1,
    feedback: str | None = None,
    previous: str | None = None,
) -> str:
    """Run the test writer and return the feature test file content."""
    system, task, tools, state = build_context(ctx, spec, feedback)
    if previous:
        state.content = previous

    def on_submit(_result: TestFileSummary) -> str | None:
        if not state.content:
            return "write the test file with write_test_file before submitting"
        problems = ctx.language.static_problems(state.content, spec.requirement_ids)
        if problems:
            return "fix these format problems first:\n- " + "\n- ".join(problems)
        return None

    run_agent(
        ctx.models,
        "test_writer",
        system,
        task,
        tools,
        TestFileSummary,
        max_turns=40,
        tags={"stage": "tests", "task": spec.id, "attempt": str(attempt)},
        submit_description="Submit when the test file is final.",
        on_submit=on_submit,
    )
    out = spec_dir(ctx.run_dir, spec.id)
    suffix = ctx.profile.feature_suffix
    (out / f"test_feature.attempt{attempt}{suffix}").write_text(state.content, encoding="utf-8")
    write_json(out / f"testwriter.attempt{attempt}.json", {"base_runs": state.base_runs})
    return state.content


def feature_test_ids(results: dict[str, str], test_path: str) -> list[str]:
    return sorted(t for t in results if t.startswith(test_path + "::"))


def load_text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def render_test_sh(profile: Profile) -> str:
    """The task's tests/test.sh for the profile's test runner."""
    from taskforge.environment import render_template

    test = profile.test
    targets = list(test.suite_paths)
    if not any(test.feature_test_file.startswith(p.rstrip("/") + "/") for p in targets):
        targets.append(test.feature_test_file)
    if test.adapter == "vitest":
        from taskforge.adapters.vitest_adapter import VitestAdapter

        return render_template(
            "test_vitest.sh.j2",
            trim=True,
            base_commit=profile.base_commit,
            workdir=profile.environment.workdir,
            restore_paths=test.restore_paths,
            feature_test_file=test.feature_test_file,
            suffix=profile.feature_suffix,
            vitest_config=VitestAdapter(profile).config_files()["vitest.config.mjs"].rstrip("\n"),
            timeout_sec=test.timeout_sec,
            targets=" ".join(targets),
        )
    if test.adapter == "ctest":
        from taskforge.adapters.ctest_adapter import CtestAdapter

        assert test.ctest is not None
        files = CtestAdapter(profile).config_files()
        return render_template(
            "test_ctest.sh.j2",
            trim=True,
            base_commit=profile.base_commit,
            workdir=profile.environment.workdir,
            restore_paths=test.restore_paths,
            feature_test_file=test.feature_test_file,
            suffix=profile.feature_suffix,
            config_files=[(k, v.rstrip("\n")) for k, v in sorted(files.items())],
            configure_command=test.ctest.configure_command,
            runner=CtestAdapter.RUNNER_NAME,
            timeout_sec=test.timeout_sec,
            targets=" ".join(targets),
        )
    return render_template(
        "test_pytest.sh.j2",
        trim=True,
        base_commit=profile.base_commit,
        workdir=profile.environment.workdir,
        restore_paths=test.restore_paths,
        remove_untracked=["conftest.py"],
        restore_if_tracked=[],
        feature_test_file=test.feature_test_file,
        pytest_ini=(test.pytest_ini or "[pytest]\n").rstrip("\n"),
        timeout_sec=test.timeout_sec,
        targets=" ".join(targets),
    )
