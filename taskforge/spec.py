"""Feature spec model, spec writer and `instruction.md` renderer.

The spec (saved as `spec.json` in the run folder, never in the task package) is the single
source of truth: the implementer and the test writer each work from it alone, and the
reconciliation reviewer decides disagreements against it.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Literal

from jinja2 import Environment, PackageLoader, StrictUndefined
from pydantic import BaseModel, Field, field_validator

from taskforge.agent import TreeTools, run_agent
from taskforge.capability_map import load_capability_map, render_excerpt
from taskforge.context import RunContext
from taskforge.hashing import read_json, write_json
from taskforge.ideation import Candidate
from taskforge.prompts import render_prompt
from taskforge.repo import checkout_tree, ensure_clone


class ApiEntry(BaseModel):
    name: str
    kind: Literal["function", "class", "method", "parameter", "attribute", "setting"]
    signature: str
    importable_from: str
    description: str


class Requirement(BaseModel):
    id: str = Field(description="R1, R2, ... in order.")
    text: str = Field(description="One testable sentence with input and exact expected result.")


class Example(BaseModel):
    description: str
    language: str = Field(description="Code fence language, e.g. python, console, ts.")
    code: str
    expected_output: str = Field(description="Exact expected output, or empty if none.")


class FeatureSpec(BaseModel):
    id: str
    title: str
    family: str
    change_kind: str
    summary: str
    motivation: str
    public_api: list[ApiEntry]
    requirements: list[Requirement]
    examples: list[Example]
    edge_cases: list[str]
    out_of_scope: list[str]
    compatibility: list[str]

    @field_validator("requirements")
    @classmethod
    def _numbered(cls, reqs: list[Requirement]) -> list[Requirement]:
        if not 3 <= len(reqs) <= 10:
            raise ValueError(f"expected 3 to 10 requirements, got {len(reqs)}")
        for i, r in enumerate(reqs, start=1):
            if r.id != f"R{i}":
                raise ValueError(f"requirements must be numbered R1..Rn in order; got {r.id}")
        return reqs

    @property
    def requirement_ids(self) -> list[str]:
        return [r.id for r in self.requirements]

    @property
    def public_names(self) -> list[str]:
        return sorted({a.name for a in self.public_api})


_DOC_ENV = Environment(
    loader=PackageLoader("taskforge", "templates"),
    undefined=StrictUndefined,
    keep_trailing_newline=True,
    autoescape=False,
    trim_blocks=True,
    lstrip_blocks=True,
)


def render_instruction(spec: FeatureSpec) -> str:
    text = _DOC_ENV.get_template("instruction.md.j2").render(spec=spec)
    # collapse runs of blank lines left by the template
    return re.sub(r"\n{3,}", "\n\n", text).rstrip() + "\n"


def relevant_modules(cmap: dict[str, object], files: list[str]) -> list[str]:
    modules = cmap["modules"]
    assert isinstance(modules, dict)
    wanted = [m for m, e in modules.items() if e["path"] in files]
    pkg = cmap.get("public_package")
    if isinstance(pkg, str) and pkg in modules and pkg not in wanted:
        wanted.append(pkg)
    return wanted


def write_spec(ctx: RunContext, card: Candidate) -> FeatureSpec:
    profile = ctx.profile
    repo = ensure_clone(profile.repo_url, ctx.repo_dir, profile.base_commit)
    tree = checkout_tree(
        repo, profile.base_commit, ctx.settings.work_dir / "trees" / f"{profile.name}-base"
    )
    cmap = load_capability_map(ctx.run_dir)
    excerpt = render_excerpt(
        cmap, modules=relevant_modules(cmap, card.files_likely_touched), max_chars=30_000
    )
    system = render_prompt("spec_writer_system", repo_url=profile.repo_url)
    task = render_prompt(
        "spec_writer",
        repo_url=profile.repo_url,
        base_ref=profile.base_ref,
        card=card,
        style_notes=profile.style_notes,
        capability_map=excerpt,
    )
    result = run_agent(
        ctx.models,
        "spec_writer",
        system,
        task,
        TreeTools(tree).tools(),
        FeatureSpec,
        max_turns=30,
        tags={"stage": "spec", "task": card.id},
        submit_description="Submit the complete feature specification. Call exactly once.",
    )
    assert result.result is not None
    spec = result.result.model_copy(
        update={"id": card.id, "family": card.family, "change_kind": card.change_kind}
    )
    save_spec(ctx.run_dir, spec)
    return spec


def spec_dir(run_dir: Path, task_id: str) -> Path:
    path = run_dir / "tasks" / task_id
    path.mkdir(parents=True, exist_ok=True)
    return path


def save_spec(run_dir: Path, spec: FeatureSpec, version: int | None = None) -> None:
    out = spec_dir(run_dir, spec.id)
    write_json(out / "spec.json", spec.model_dump())
    (out / "instruction.md").write_text(render_instruction(spec), encoding="utf-8")
    if version is not None:
        write_json(out / f"spec.v{version}.json", spec.model_dump())


def load_spec(run_dir: Path, task_id: str) -> FeatureSpec:
    return FeatureSpec.model_validate(read_json(run_dir / "tasks" / task_id / "spec.json"))
