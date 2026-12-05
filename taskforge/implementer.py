"""Implementer: a tool-using agent that writes the reference solution from the spec alone.

It works in a scratch git worktree at the base commit. Guard rails:
- writes are refused outside source, docs and changelog paths (tests, build and CI config,
  dependency files are forbidden by the profile);
- the final patch is checked again: any forbidden or unclassified path rejects it.
The implementer never sees the hidden tests (it cannot: they are written separately).
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from pydantic import BaseModel
from unidiff.patch import PatchSet

from taskforge.agent import Tool, ToolError, TreeTools, run_agent
from taskforge.capability_map import load_capability_map, render_excerpt
from taskforge.context import RunContext
from taskforge.execution import ExecRequest
from taskforge.hashing import write_json
from taskforge.profile import Profile
from taskforge.prompts import render_prompt
from taskforge.repo import apply_patch, checkout_tree, diff_worktree, ensure_clone
from taskforge.spec import FeatureSpec, relevant_modules, render_instruction, spec_dir
from taskforge.testrun import run_tests


class ImplementationSummary(BaseModel):
    summary: str


class GuardRailError(RuntimeError):
    pass


def write_guard(profile: Profile) -> Callable[[str], str | None]:
    def guard(path: str) -> str | None:
        kind = profile.classify_path(path)
        if kind == "forbidden":
            return f"{path} is off limits (tests, build, CI and dependency files may not change)"
        if kind == "other":
            return f"{path} is not a source, docs or changelog file of this project"
        return None

    return guard


def patch_paths(patch: str) -> list[str]:
    paths: set[str] = set()
    for pf in PatchSet(patch):
        for p in (pf.source_file, pf.target_file):
            if p and p != "/dev/null":
                paths.add(p[2:] if p.startswith(("a/", "b/")) else p)
    return sorted(paths)


def check_patch(profile: Profile, patch: str) -> list[str]:
    """Guard-rail problems with a patch (empty list = acceptable)."""
    problems: list[str] = []
    if not patch.strip():
        return ["the patch is empty"]
    guard = write_guard(profile)
    for path in patch_paths(patch):
        problem = guard(path)
        if problem:
            problems.append(problem)
    if not any(profile.classify_path(p) == "source" for p in patch_paths(patch)):
        problems.append("the patch changes no source file")
    return problems


def source_line_count(profile: Profile, patch: str) -> int:
    total = 0
    for pf in PatchSet(patch):
        path = pf.path
        if profile.classify_path(path) == "source":
            total += pf.added + pf.removed
    return total


@dataclass
class ContainerTools:
    """Tools that run inside the task environment with the current tree's diff applied."""

    ctx: RunContext
    tree: Path
    label: str

    def _diff(self) -> str:
        return diff_worktree(self.tree)

    def run_tests(self, args: dict[str, Any]) -> str:
        targets = [str(t) for t in args.get("targets") or []]
        if not targets:
            raise ToolError("give at least one test file or test id in `targets`")
        for t in targets:
            if t.startswith("-") or ".." in t:
                raise ToolError(f"bad target {t!r}")
        run = run_tests(
            self.ctx.executor,
            self.ctx.profile,
            self.ctx.env_image,
            patches=[self._diff()],
            targets=targets,
            label=f"{self.label}:run_tests",
            timeout_sec=600,
        )
        counts: dict[str, int] = {}
        for outcome in run.results.values():
            counts[outcome] = counts.get(outcome, 0) + 1
        failing = sorted(t for t, o in run.results.items() if o in ("failed", "error"))
        head = f"results: {counts or 'no tests ran'}"
        if failing:
            head += "\nfailing:\n" + "\n".join(failing[:30])
        return head + "\n\nlog tail:\n" + run.log[-6000:]

    def run_python(self, args: dict[str, Any]) -> str:
        code = str(args.get("code", ""))
        if not code.strip():
            raise ToolError("`code` is empty")
        patch = self._diff()
        env = self.ctx.profile.environment
        if env.snippet_command is None:
            run = "timeout 120 python /tf/in/snippet.py"
            name = "snippet.py"
        else:
            # The snippet runs from inside the work dir so the project's own module
            # resolution applies; it is removed afterwards.
            ext = self.ctx.language.source_suffixes[0]
            name = f"snippet{ext}"
            target = f"{env.workdir}/.taskforge-snippet{ext}"
            run = f"cp /tf/in/{name} {target} && timeout 120 " + env.snippet_command.format(
                file=target
            )
        script = "\n".join(
            [
                "set -u",
                f"cd {env.workdir}",
                "git apply --whitespace=nowarn /tf/in/change.diff 2>&1 || echo 'PATCH FAILED'",
                f'{run} > /tf/out/out.txt 2>&1; echo "exit=$?" >> /tf/out/out.txt',
            ]
        )
        result = self.ctx.executor.run(
            ExecRequest(
                image=self.ctx.env_image,
                script=script + "\n",
                files={"change.diff": patch, name: code},
                collect=("out.txt",),
                label=f"{self.label}:run_{self.ctx.language.name}",
                timeout_sec=300,
            )
        )
        out = result.outputs.get("out.txt", result.stdout + result.stderr)
        return out[-12000:]

    def _snippet_tool(self, obj: dict[str, Any]) -> Tool:
        language = self.ctx.language
        name, description = _snippet_tool_spec(language.name, language.display)
        return Tool(
            name,
            description,
            {**obj, "properties": {"code": {"type": "string"}}, "required": ["code"]},
            self.run_python,
        )

    def tools(self) -> list[Tool]:
        obj = {"type": "object", "additionalProperties": False}
        return [
            Tool(
                "run_tests",
                "Run existing tests (files or test ids, e.g. 'tests/test_options.py') in the "
                "project's test environment with your current changes applied. No network.",
                {
                    **obj,
                    "properties": {"targets": {"type": "array", "items": {"type": "string"}}},
                    "required": ["targets"],
                },
                self.run_tests,
            ),
            self._snippet_tool(obj),
        ]


def _snippet_tool_spec(language_name: str, display: str) -> tuple[str, str]:
    if language_name == "python":
        return (
            "run_python",
            "Run a Python snippet in the project's environment with your current changes "
            "applied (the package is installed in editable mode). Returns stdout/stderr.",
        )
    return (
        f"run_{language_name}",
        f"Run a {display} snippet (a whole module, imports included, e.g. the package's "
        "public entry point) in the project's environment with your current changes applied. "
        "Returns stdout/stderr.",
    )


def changelog_note(profile: Profile) -> str:
    if not profile.changelog_file:
        return "This project has no changelog file."
    return (
        f"Add an entry to `{profile.changelog_file}` in the project's format. If the top "
        "section is an already released version, add a new section above it for the next "
        "minor version marked `Unreleased`."
    )


def likely_files(ctx: RunContext, spec: FeatureSpec) -> list[str]:
    """Files the ideation card expected the feature to touch (empty if unknown)."""
    path = ctx.run_dir / "ideation" / "selection.json"
    if not path.is_file():
        return []
    from taskforge.ideation import load_selection

    card = load_selection(ctx.run_dir)["cards"].get(spec.id)
    return list(card["files_likely_touched"]) if card else []


def implement(
    ctx: RunContext,
    spec: FeatureSpec,
    attempt: int = 1,
    feedback: str | None = None,
    previous_patch: str | None = None,
) -> str:
    """Run the implementer and return the solution patch (raises GuardRailError)."""
    profile = ctx.profile
    repo = ensure_clone(profile.repo_url, ctx.repo_dir, profile.base_commit)
    tree = checkout_tree(
        repo, profile.base_commit, ctx.settings.work_dir / "trees" / f"{spec.id}-impl"
    )
    if previous_patch:
        apply_patch(tree, previous_patch)
    cmap = load_capability_map(ctx.run_dir)
    excerpt = render_excerpt(
        cmap, modules=relevant_modules(cmap, likely_files(ctx, spec)), max_chars=20_000
    )
    task = render_prompt(
        "implementer",
        repo_url=profile.repo_url,
        base_ref=profile.base_ref,
        instruction=render_instruction(spec),
        style_notes=profile.style_notes,
        changelog_note=changelog_note(profile),
        capability_map=excerpt,
        feedback=feedback,
    )
    label = f"impl:{spec.id}:{attempt}"
    tools = [
        *TreeTools(tree, writable=True, write_guard=write_guard(profile)).tools(),
        *ContainerTools(ctx, tree, label).tools(),
    ]
    run_agent(
        ctx.models,
        "implementer",
        render_prompt(
            "implementer_system", repo_url=profile.repo_url, **ctx.language.prompt_vars()
        ),
        task,
        tools,
        ImplementationSummary,
        max_turns=60,
        tags={"stage": "implement", "task": spec.id, "attempt": str(attempt)},
        submit_description="Submit when the implementation, docs and changelog are complete.",
    )
    patch = diff_worktree(tree)
    out = spec_dir(ctx.run_dir, spec.id)
    (out / f"solution.attempt{attempt}.patch").write_text(patch, encoding="utf-8")
    problems = check_patch(profile, patch)
    write_json(
        out / f"implementer.attempt{attempt}.json",
        {"problems": problems, "source_lines": source_line_count(profile, patch) if patch else 0},
    )
    if problems:
        raise GuardRailError(f"{spec.id}: patch rejected by guard rails: {problems}")
    return patch
