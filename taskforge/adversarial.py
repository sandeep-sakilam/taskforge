"""Validation gauntlet, part 3: G9 decoys, G10 traceability, G11 leak check,
G12 upstream absence, G13 scope and G14 independent solve (diagnostic)."""

from __future__ import annotations

import ast
import re
import shlex
from collections.abc import Callable
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

from taskforge.capability_map import load_capability_map, public_names
from taskforge.context import RunContext
from taskforge.environment import ImageBuildError, render_dockerfile, render_dockerfile_with
from taskforge.gates import GateResult
from taskforge.hashing import read_json, write_json
from taskforge.implementer import check_patch, source_line_count
from taskforge.languages import Language
from taskforge.languages.base import LintUnavailable
from taskforge.mutation import changed_lines, mutant_patch, patched_sources
from taskforge.package import task_test_file
from taskforge.profile import Profile
from taskforge.prompts import render_prompt
from taskforge.spec import load_spec
from taskforge.testrun import TestRun, run_tests

# --- G9 decoys ---------------------------------------------------------------------------


class Edit(BaseModel):
    path: str
    old: str
    new: str


class Decoy(BaseModel):
    summary: str = Field(description="One sentence: what the decoy gets wrong.")
    edits: list[Edit]


def _python() -> Language:
    from taskforge.languages.python import PythonLanguage

    return PythonLanguage()


def pick_requirements(
    tests: str, requirement_ids: list[str], n: int = 3, language: Language | None = None
) -> list[str]:
    """`n` requirements to target, spread over the list (the most-tested first on ties)."""
    tags = (language or _python()).requirement_tags(tests)
    counts = {r: sum(r in ids for ids in tags.values()) for r in requirement_ids}
    ranked = sorted(requirement_ids, key=lambda r: (-counts[r], requirement_ids.index(r)))
    if len(ranked) <= n:
        return list(requirement_ids)
    step = len(ranked) / n
    return sorted({ranked[int(i * step)] for i in range(n)}, key=requirement_ids.index)


def _python_compiles(files: dict[str, str]) -> dict[str, str | None]:
    return _python().compile_errors(None, files, "")  # type: ignore[arg-type]


def apply_edits(
    files: dict[str, str],
    edits: list[Edit],
    compiles: Callable[[dict[str, str]], dict[str, str | None]] = _python_compiles,
) -> tuple[dict[str, str], str | None]:
    out = dict(files)
    for e in edits:
        if e.path not in out:
            return files, f"{e.path} is not a file changed by the reference patch"
        count = out[e.path].count(e.old)
        if count != 1:
            return (
                files,
                f"`old` occurs {count} times in {e.path} (must be exactly once): {e.old[:120]!r}",
            )
        out[e.path] = out[e.path].replace(e.old, e.new, 1)
    if out == files:
        return files, "the edits change nothing"
    changed = {p: t for p, t in out.items() if t != files[p]}
    for path, error in sorted(compiles(changed).items()):
        if error is not None:
            return files, f"{path} no longer compiles: {error}"
    return out, None


def windows(text: str, lines: set[int], margin: int = 25) -> str:
    """The parts of `text` around `lines`, with gaps marked."""
    src = text.splitlines()
    keep: set[int] = set()
    for ln in lines:
        keep.update(range(max(1, ln - margin), min(len(src), ln + margin) + 1))
    out, prev = [], 0
    for ln in sorted(keep):
        if prev and ln != prev + 1:
            out.append("...")
        out.append(src[ln - 1])
        prev = ln
    return "\n".join(out)


def run_decoys(ctx: RunContext, task_dir: Path, task_id: str, n: int = 3) -> GateResult:
    profile = ctx.profile
    spec = load_spec(ctx.run_dir, task_id)
    patch = (task_dir / "solution" / "solution.patch").read_text(encoding="utf-8")
    tests = task_test_file(task_dir, profile).read_text(encoding="utf-8")
    f2p: list[str] = read_json(task_dir / "tests" / "fail_to_pass.json")
    language = ctx.language
    tags = language.requirement_tags(tests)
    lines = changed_lines(patch, profile)
    sources = patched_sources(ctx, patch, sorted(lines), f"{task_id}-decoy")
    shown = {p: windows(sources[p], lines[p]) for p in sorted(lines)}
    feature = profile.test.feature_test_file
    records: list[dict[str, Any]] = []
    for rid in pick_requirements(tests, spec.requirement_ids, n, language):
        text = next(r.text for r in spec.requirements if r.id == rid)
        feedback: str | None = None
        decoy_files: dict[str, str] | None = None
        decoy: Decoy | None = None
        for attempt in (1, 2, 3):
            decoy = ctx.models.structured(
                "decoy_writer",
                render_prompt(
                    "decoy_writer_system",
                    repo_url=profile.repo_url,
                    **ctx.language.prompt_vars(),
                ),
                render_prompt(
                    "decoy_writer",
                    instruction=(task_dir / "instruction.md").read_text(encoding="utf-8"),
                    patch=patch,
                    files=shown,
                    requirement_id=rid,
                    requirement_text=text,
                    feedback=feedback,
                    **ctx.language.prompt_vars(),
                ),
                Decoy,
                tags={"stage": "decoy", "task": task_id, "req": rid, "attempt": str(attempt)},
            )
            changed, error = apply_edits(
                sources,
                decoy.edits,
                lambda fs, rid=rid, attempt=attempt: language.compile_errors_with(  # type: ignore[misc]
                    ctx, fs, f"decoy:{task_id}:{rid}:{attempt}", sources
                ),
            )
            if error is None:
                decoy_files = changed
                break
            feedback = error
        if decoy_files is None or decoy is None:
            records.append({"requirement": rid, "applied": False, "error": feedback})
            continue
        extra = "".join(
            mutant_patch(p, sources[p], decoy_files[p])
            for p in sorted(decoy_files)
            if decoy_files[p] != sources[p]
        )
        run = run_tests(
            ctx.executor,
            profile,
            ctx.env_image,
            patches=[patch, extra],
            test_files={feature: tests},
            targets=[feature],
            label=f"g9:{task_id}:{rid}",
        )
        failing = sorted(t for t in f2p if run.results.get(t) != "passed")
        score = (len(f2p) - len(failing)) / len(f2p) if f2p else 1.0
        tagged = [t for t in failing if rid in tags.get(language.test_key(t), [])]
        records.append(
            {
                "requirement": rid,
                "applied": True,
                "summary": decoy.summary,
                "score": round(score, 4),
                "failing_tests": failing[:20],
                "failing_tagged": tagged[:20],
                "caught": score < 1.0 and bool(tagged),
                "patch": extra,
            }
        )
    write_json(task_dir / "evidence" / "decoys.json", records)
    applied = [r for r in records if r["applied"]]
    ok = bool(applied) and all(r["caught"] for r in applied)
    parts = [
        f"{r['requirement']}: "
        + (
            f"score {r['score']}, tagged failures {len(r['failing_tagged'])}"
            if r["applied"]
            else f"not applied ({r['error']})"
        )
        for r in records
    ]
    missed = [r for r in applied if not r["caught"]]
    detail = "; ".join(parts)
    if missed:
        detail += "\nDecoys the tests did not catch (strengthen tests for these requirements):\n"
        detail += "\n".join(f"- {r['requirement']}: {r['summary']}" for r in missed)
    return GateResult(
        "G9",
        ok,
        detail,
        {"decoys": [{k: v for k, v in r.items() if k != "patch"} for r in records]},
    )


# --- G10 traceability --------------------------------------------------------------------


def used_public_names(tests: str, package: str) -> set[str]:
    """Dotted names the tests take from the public package: `pkg.X(.Y)` attribute chains
    and `from pkg[.mod] import X`."""
    tree = ast.parse(tests)
    names: set[str] = set()
    aliases = {package}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for a in node.names:
                if a.name == package or a.name.startswith(package + "."):
                    aliases.add(a.asname or a.name)
        elif isinstance(node, ast.ImportFrom) and node.module:
            if node.module == package or node.module.startswith(package + "."):
                for a in node.names:
                    names.add(f"{node.module}.{a.name}")
    for node in ast.walk(tree):
        if isinstance(node, ast.Attribute):
            parts: list[str] = []
            cur: ast.expr = node
            while isinstance(cur, ast.Attribute):
                parts.append(cur.attr)
                cur = cur.value
            if isinstance(cur, ast.Name) and cur.id in aliases:
                base = package if cur.id == package else cur.id
                names.add(".".join([base, *reversed(parts)]))
    return names


def gate_traceability(ctx: RunContext, task_dir: Path, task_id: str) -> GateResult:
    spec = load_spec(ctx.run_dir, task_id)
    language = ctx.language
    package = ctx.profile.public_package
    tests = task_test_file(task_dir, ctx.profile).read_text(encoding="utf-8")
    instruction = (task_dir / "instruction.md").read_text(encoding="utf-8")
    problems = language.static_problems(tests, spec.requirement_ids)
    cmap = load_capability_map(ctx.run_dir)
    known = (
        public_names(cmap, package)
        if language.name == "python"
        else language.public_names(cmap, package)
    ) | language.exported_names(ctx)
    unknown = language.unknown_names(tests, known, instruction, package)
    if unknown:
        problems.append(f"names neither at the base commit nor in instruction.md: {unknown}")
    tags = language.requirement_tags(tests)
    coverage = {r: sorted(t for t, ids in tags.items() if r in ids) for r in spec.requirement_ids}
    return GateResult(
        "G10",
        not problems,
        "every test is tagged, every requirement is tested, every name is known"
        if not problems
        else "; ".join(problems),
        {"coverage": coverage, "problems": problems},
    )


# --- G11 leak check ----------------------------------------------------------------------

_TOKEN = re.compile(r"\w+")
NGRAM = 20
MIN_LINE = 50


def _ngrams(text: str, n: int) -> set[tuple[str, ...]]:
    toks = _TOKEN.findall(text)
    return {tuple(toks[i : i + n]) for i in range(len(toks) - n + 1)}


def added_text(patch: str, keep: Callable[[str], bool] | None = None) -> str:
    """Added lines of the patch, optionally only for files where `keep(path)` is true."""
    out: list[str] = []
    current = ""
    for ln in patch.splitlines():
        if ln.startswith("+++ "):
            current = ln[4:].removeprefix("b/")
        elif ln.startswith("+") and (keep is None or keep(current)):
            out.append(ln[1:])
    return "\n".join(out)


def leak_findings(
    instruction: str,
    patch: str,
    tests: str,
    allowed: list[str] | None = None,
    language: Language | None = None,
) -> list[str]:
    """Long lines, long word runs and test names the instruction shares with the patch's
    code or the tests. Lines of `allowed` text (the original spec, written before the patch
    and the tests existed, so it cannot contain either) are removed from the instruction
    first: what is left is text added later (spec clarifications during reconciliation,
    where the reviewer has seen both sides), which is the only way either could leak in."""
    findings: list[str] = []
    example_lines = {ln.strip() for block in allowed or [] for ln in block.splitlines()}
    own = "\n".join(
        ln for ln in instruction.splitlines() if not ln.strip() or ln.strip() not in example_lines
    )
    for name, text, mine in (("patch", patch, own), ("tests", tests, own)):
        their_lines = {ln.strip() for ln in text.splitlines() if len(ln.strip()) >= MIN_LINE}
        for ln in mine.splitlines():
            if ln.strip() in their_lines:
                findings.append(f"line shared with the {name}: {ln.strip()[:100]!r}")
        shared = _ngrams(mine, NGRAM) & _ngrams(text, NGRAM)
        if shared:
            sample = " ".join(sorted(shared)[0])
            findings.append(
                f"{len(shared)} {NGRAM}-word runs shared with the {name}, e.g. {sample[:120]!r}"
            )
    for test in sorted((language or _python()).requirement_tags(tests)):
        if re.search(rf"\b{re.escape(test)}\b", instruction):
            findings.append(f"mentions test name {test}")
    return findings


def original_instruction(run_dir: Path, task_id: str) -> str:
    """instruction.md as first written, before any reconciliation clarified the spec."""
    from taskforge.spec import FeatureSpec, render_instruction, spec_dir

    v1 = spec_dir(run_dir, task_id) / "spec.v1.json"
    spec = (
        FeatureSpec.model_validate(read_json(v1)) if v1.is_file() else load_spec(run_dir, task_id)
    )
    return render_instruction(spec)


def gate_leak(ctx: RunContext, task_dir: Path, task_id: str) -> GateResult:
    profile = ctx.profile
    patch = (task_dir / "solution" / "solution.patch").read_text(encoding="utf-8")
    code = added_text(patch, lambda p: profile.classify_path(p) == "source")
    findings = leak_findings(
        (task_dir / "instruction.md").read_text(encoding="utf-8"),
        code,
        task_test_file(task_dir, profile).read_text(encoding="utf-8"),
        [original_instruction(ctx.run_dir, task_id)],
        ctx.language,
    )
    return GateResult(
        "G11",
        not findings,
        "no shared long lines, code runs or test names"
        if not findings
        else "; ".join(findings[:10]),
        {"findings": findings},
    )


# --- G12 upstream absence ----------------------------------------------------------------


def upstream_commit(run_dir: Path) -> dict[str, str]:
    value = read_json(run_dir / "upstream.json")
    assert isinstance(value, dict)
    return value


SOURCE_OVERLAY = "source-overlay"


def upstream_overlay_dockerfile(profile: Profile, commit: str) -> str:
    """The base environment with the upstream commit's versions of the source files laid over
    it: used when the upstream head itself can no longer be installed with the profile's
    toolchain (for example after a package-manager change upstream)."""
    pathspecs = " ".join(shlex.quote(f":(glob){g}") for g in profile.source_globs)
    return render_dockerfile_with(
        profile,
        extra_install=[
            f"git fetch -q --depth 1 origin {commit}",
            f"git checkout -q {commit} -- {pathspecs}",
        ],
    )


def gate_upstream(ctx: RunContext, task_dir: Path, task_id: str) -> GateResult:
    profile = ctx.profile
    up = upstream_commit(ctx.run_dir)
    f2p: list[str] = read_json(task_dir / "tests" / "fail_to_pass.json")
    feature = profile.test.feature_test_file
    test_files = {feature: task_test_file(task_dir, profile).read_text(encoding="utf-8")}

    def run_on(dockerfile: str) -> TestRun:
        return run_tests(
            ctx.executor,
            profile,
            ctx.register_image(dockerfile),
            test_files=test_files,
            targets=[feature],
            label=f"g12:{task_id}",
        )

    # The run records the first time the upstream head fails to build, so later tasks and a
    # replay take the same path without another build attempt.
    if up.get("mode") != SOURCE_OVERLAY:
        try:
            run = run_on(render_dockerfile(profile, commit=up["commit"], ref=up["branch"]))
        except ImageBuildError as exc:
            up = {**up, "mode": SOURCE_OVERLAY, "build_error": _last_error_line(str(exc))}
            write_json(ctx.run_dir / "upstream.json", up)
    if up.get("mode") == SOURCE_OVERLAY:
        run = run_on(upstream_overlay_dockerfile(profile, up["commit"]))
    passing = sorted(t for t in f2p if run.results.get(t) == "passed")
    share = len(passing) / len(f2p) if f2p else 1.0
    ran = any(t in run.results for t in f2p) or "error" in run.results.values()
    ok = share < 0.5
    overlay = up.get("mode") == SOURCE_OVERLAY
    detail = (
        f"{len(passing)}/{len(f2p)} feature tests pass on upstream {up['branch']} "
        f"@ {up['commit'][:12]}"
        + (" (upstream sources over the base dependencies)" if overlay else "")
        + ("; flagged: some pass" if passing else "")
        + ("" if ran else "; note: the feature tests did not run there")
    )
    return GateResult(
        "G12",
        ok,
        detail,
        {"upstream": up, "passing": passing, "share": round(share, 4), "flag": bool(passing)},
    )


def _last_error_line(text: str) -> str:
    """The most telling line of a docker build error (the tool's own error message)."""
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    for ln in reversed(lines):
        if re.search(r"ERR_|Error|error:|Unsupported", ln) and not ln.startswith("ERROR: failed"):
            return ln[:300]
    return lines[-1][:300] if lines else "build failed"


# --- G13 scope ---------------------------------------------------------------------------


def lint_problems(ctx: RunContext, patch: str, task_id: str) -> list[str]:
    """New findings of the repository's own lint configuration on the changed source files
    (findings already present at base are ignored)."""
    from taskforge.repo import checkout_tree, ensure_clone

    profile = ctx.profile
    paths = sorted(changed_lines(patch, profile))
    if not paths:
        return []
    repo = ensure_clone(profile.repo_url, ctx.repo_dir, profile.base_commit)
    base = checkout_tree(
        repo, profile.base_commit, ctx.settings.work_dir / "trees" / f"{task_id}-lint-base"
    )
    after_root = ctx.settings.work_dir / "trees" / f"{task_id}-lint-after"
    patched_sources(ctx, patch, paths, f"{task_id}-lint-after")
    language = ctx.language
    before = language.lint_findings(ctx, base, paths, f"{task_id}:base")
    after = language.lint_findings(ctx, after_root, paths, f"{task_id}:after")
    remaining = list(before)
    new = []
    for f in after:
        if f in remaining:
            remaining.remove(f)
        else:
            new.append(f)
    return new


def gate_scope(ctx: RunContext, task_dir: Path, task_id: str) -> GateResult:
    profile = ctx.profile
    patch = (task_dir / "solution" / "solution.patch").read_text(encoding="utf-8")
    problems = list(check_patch(profile, patch))
    lines = source_line_count(profile, patch)
    if lines > profile.limits.max_source_lines:
        problems.append(f"{lines} changed source lines (limit {profile.limits.max_source_lines})")
    if lines < profile.limits.min_source_lines:
        problems.append(
            f"only {lines} changed source lines (minimum {profile.limits.min_source_lines})"
        )
    lint_note = "lint clean"
    try:
        lint = lint_problems(ctx, patch, task_id)
    except LintUnavailable as exc:
        linter = ctx.language.prompt_vars()["linter"]
        lint, lint_note = (
            [],
            f"lint not checked (the repository's {linter} config did not load: {exc})",
        )
    if lint:
        problems.append(f"new lint findings: {lint[:5]}")
    return GateResult(
        "G13",
        not problems,
        f"{lines} source lines; only source, docs and changelog; {lint_note}"
        if not problems
        else "; ".join(problems),
        {"source_lines": lines, "lint": lint, "problems": problems},
    )


def adversarial_stage(ctx: RunContext, task_dir: Path, task_id: str) -> list[GateResult]:
    """G9-G13 in order, each saved to evidence/."""
    from taskforge.gates import save_gate

    return [
        save_gate(task_dir, gate_traceability(ctx, task_dir, task_id)),
        save_gate(task_dir, gate_leak(ctx, task_dir, task_id)),
        save_gate(task_dir, gate_scope(ctx, task_dir, task_id)),
        save_gate(task_dir, gate_upstream(ctx, task_dir, task_id)),
        save_gate(task_dir, run_decoys(ctx, task_dir, task_id)),
    ]
