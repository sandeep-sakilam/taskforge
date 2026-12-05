"""Capability map: a structured, model-readable map of what the repository can do.

- Public API inventory from the AST (modules, classes, functions, signatures, exports).
- Extension points: base classes subclassed inside the package, methods meant to be
  overridden (raise NotImplementedError), decorator factories, settings-style keyword
  parameters of key constructors.
- Test-to-module map from a coverage run with per-test contexts (pytest-cov in an analysis
  image derived from the task environment; the task image itself is unchanged).
- Style notes from the profile.

The map is what prompts reason over: `render_excerpt` gives a bounded text view. Whole files
are never dumped into prompts.
"""

from __future__ import annotations

import ast
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from taskforge.context import RunContext
from taskforge.environment import render_dockerfile_with
from taskforge.execution import ExecRequest
from taskforge.hashing import read_json, write_json
from taskforge.repo import checkout_tree, ensure_clone

COVERAGE_PINS = ["coverage==7.6.10", "pytest-cov==6.0.0"]


@dataclass
class _Ctx:
    module: str
    path: str


def _sig(node: ast.FunctionDef | ast.AsyncFunctionDef) -> str:
    args = ast.unparse(node.args)
    ret = f" -> {ast.unparse(node.returns)}" if node.returns is not None else ""
    return f"{node.name}({args}){ret}"


def _doc1(node: ast.AST) -> str:
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Module)):
        doc = ast.get_docstring(node) or ""
        for line in doc.strip().splitlines():
            if line.strip():
                return line.strip()[:160]
    return ""


def _raises_not_implemented(node: ast.FunctionDef | ast.AsyncFunctionDef) -> bool:
    for sub in ast.walk(node):
        if isinstance(sub, ast.Raise) and sub.exc is not None:
            target = sub.exc.func if isinstance(sub.exc, ast.Call) else sub.exc
            if isinstance(target, ast.Name) and target.id == "NotImplementedError":
                return True
    return False


def _is_decorator_factory(node: ast.FunctionDef) -> bool:
    """A function that defines and returns an inner function (decorator or factory)."""
    inner = {n.name for n in node.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}
    for sub in ast.walk(node):
        if isinstance(sub, ast.Return) and isinstance(sub.value, ast.Name):
            if sub.value.id in inner:
                return True
    return False


def module_name(rel_path: str, package_dir: str) -> str:
    """'src/click/core.py' with package dir 'src/click' -> 'click.core'."""
    parent = str(Path(package_dir).parent)
    rel = rel_path[len(parent) + 1 :] if parent not in (".", "") else rel_path
    mod = rel[:-3].replace("/", ".")
    return mod[: -len(".__init__")] if mod.endswith(".__init__") else mod


def inventory(tree_root: Path, package_dirs: list[str]) -> dict[str, Any]:
    """Public API inventory and extension points for the package directories."""
    modules: dict[str, Any] = {}
    class_bases: dict[str, list[str]] = {}
    for package_dir in package_dirs:
        base = tree_root / package_dir
        for path in sorted(base.rglob("*.py")):
            rel = path.relative_to(tree_root).as_posix()
            mod = module_name(rel, package_dir)
            if any(part.startswith("_") and part != "__init__" for part in mod.split(".")[1:]):
                private_module = True
            else:
                private_module = False
            tree = ast.parse(path.read_text(encoding="utf-8"))
            entry: dict[str, Any] = {
                "path": rel,
                "private": private_module,
                "doc": _doc1(tree),
                "classes": {},
                "functions": {},
                "exports": [],
            }
            for node in tree.body:
                if isinstance(node, ast.ClassDef) and not node.name.startswith("_"):
                    bases = [ast.unparse(b) for b in node.bases]
                    class_bases[f"{mod}.{node.name}"] = bases
                    methods: dict[str, Any] = {}
                    for item in node.body:
                        if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)) and (
                            not item.name.startswith("_") or item.name == "__init__"
                        ):
                            methods[item.name] = {
                                "signature": _sig(item),
                                "doc": _doc1(item),
                                "abstract": _raises_not_implemented(item),
                            }
                    entry["classes"][node.name] = {
                        "bases": bases,
                        "doc": _doc1(node),
                        "line": node.lineno,
                        "methods": methods,
                    }
                elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and (
                    not node.name.startswith("_")
                ):
                    entry["functions"][node.name] = {
                        "signature": _sig(node),
                        "doc": _doc1(node),
                        "line": node.lineno,
                        "decorator_factory": isinstance(node, ast.FunctionDef)
                        and _is_decorator_factory(node),
                    }
                elif (
                    isinstance(node, ast.ImportFrom)
                    and rel.endswith("__init__.py")
                    and node.module != "__future__"
                ):
                    for alias in node.names:
                        name = alias.asname or alias.name
                        if not name.startswith("_"):
                            entry["exports"].append(name)
                elif isinstance(node, ast.Assign):
                    for target in node.targets:
                        if isinstance(target, ast.Name) and target.id == "__all__":
                            if isinstance(node.value, (ast.List, ast.Tuple)):
                                entry["exports"] = sorted(
                                    {
                                        e.value
                                        for e in node.value.elts
                                        if isinstance(e, ast.Constant) and isinstance(e.value, str)
                                    }
                                )
            entry["exports"] = sorted(set(entry["exports"]))
            modules[mod] = entry
    return {"modules": modules, "extension_points": _extension_points(modules, class_bases)}


def _extension_points(modules: dict[str, Any], class_bases: dict[str, list[str]]) -> dict[str, Any]:
    short_to_full = {full.rsplit(".", 1)[1]: full for full in class_bases}
    subclass_count: dict[str, list[str]] = {}
    for full, bases in class_bases.items():
        for b in bases:
            target = short_to_full.get(b.split(".")[-1].split("[")[0])
            if target and target != full:
                subclass_count.setdefault(target, []).append(full.rsplit(".", 1)[1])
    base_classes = {
        k: sorted(v) for k, v in sorted(subclass_count.items(), key=lambda kv: (-len(kv[1]), kv[0]))
    }
    overridable: list[str] = []
    decorators: list[str] = []
    for mod, entry in modules.items():
        for cname, cls in entry["classes"].items():
            for mname, meth in cls["methods"].items():
                if meth["abstract"]:
                    overridable.append(f"{mod}.{cname}.{mname}")
        for fname, fn in entry["functions"].items():
            if fn["decorator_factory"]:
                decorators.append(f"{mod}.{fname}")
    return {
        "base_classes": base_classes,
        "overridable_methods": sorted(overridable),
        "decorator_factories": sorted(decorators),
    }


def public_names(inv: dict[str, Any], public_package: str) -> set[str]:
    """Every public name (dotted and bare) that exists at the base commit."""
    names: set[str] = set()
    for mod, entry in inv["modules"].items():
        names.add(mod)
        for e in entry["exports"]:
            names.add(e)
            names.add(f"{public_package}.{e}")
        for cname, cls in entry["classes"].items():
            names.update({cname, f"{mod}.{cname}"})
            for m in cls["methods"]:
                names.add(f"{cname}.{m}")
                names.add(m)
        for f in entry["functions"]:
            names.update({f, f"{mod}.{f}"})
    return names


COVERAGE_SUMMARY = r"""
import json, os, sys
from coverage import Coverage
pkg_dirs = json.loads(sys.argv[1])
cov = Coverage(data_file="/tmp/tfcov/.coverage")
cov.load()
data = cov.get_data()
out = {}
for f in data.measured_files():
    rel = os.path.relpath(f, os.getcwd())
    if not any(rel.startswith(p + "/") for p in pkg_dirs):
        continue
    per_test = {}
    for line, ctxs in (data.contexts_by_lineno(f) or {}).items():
        for c in ctxs:
            if not c:
                continue
            test_file = c.split("::", 1)[0]
            per_test[test_file] = per_test.get(test_file, 0) + 1
    out[rel] = per_test
json.dump(out, open("/tf/out/coverage_map.json", "w"), sort_keys=True)
"""


def coverage_map(ctx: RunContext) -> dict[str, Any]:
    """Per source file, how many lines each test file executes (pytest-cov contexts)."""
    profile = ctx.profile
    dockerfile = render_dockerfile_with(
        profile, extra_install=[f"pip install --no-cache-dir {' '.join(COVERAGE_PINS)}"]
    )
    image = ctx.register_image(dockerfile)
    from taskforge.adapters import get_adapter

    adapter = get_adapter(profile)
    pkg_dirs = json.dumps(profile.package_dirs)
    cov_sources = " ".join(f"--cov={p}" for p in profile.package_dirs)
    base_cmd = adapter.run_command("/tf/in/cfg", "/tmp/tfcov/junit.xml", profile.test.suite_paths)
    cmd = base_cmd.replace(
        "python -m pytest ", f"python -m pytest -p pytest_cov {cov_sources} --cov-context=test "
    )
    script = "\n".join(
        [
            "set -u",
            f"cd {profile.environment.workdir}",
            "mkdir -p /tmp/tfcov",
            f"COVERAGE_FILE=/tmp/tfcov/.coverage {cmd} > /tmp/tfcov/log 2>&1",
            f"python /tf/in/summary.py '{pkg_dirs}' || tail -50 /tmp/tfcov/log",
        ]
    )
    files = {"summary.py": COVERAGE_SUMMARY}
    files.update({f"cfg/{k}": v for k, v in adapter.config_files().items()})
    result = ctx.executor.run(
        ExecRequest(
            image=image,
            script=script + "\n",
            files=files,
            collect=("coverage_map.json",),
            label="coverage-map",
            timeout_sec=profile.test.timeout_sec * 2,
        )
    )
    raw = result.outputs.get("coverage_map.json")
    if not raw:
        raise RuntimeError(f"coverage run produced no map:\n{result.stdout[-3000:]}")
    value = json.loads(raw)
    assert isinstance(value, dict)
    return value


def build_test_map(cov: dict[str, dict[str, int]], top: int = 5) -> dict[str, Any]:
    """Both directions: source -> top test files, test file -> top source files."""
    by_source = {
        src: [t for t, _ in sorted(tests.items(), key=lambda kv: (-kv[1], kv[0]))[:top]]
        for src, tests in sorted(cov.items())
    }
    by_test: dict[str, dict[str, int]] = {}
    for src, tests in cov.items():
        for t, n in tests.items():
            by_test.setdefault(t, {})[src] = n
    tests_to_source = {
        t: [s for s, _ in sorted(srcs.items(), key=lambda kv: (-kv[1], kv[0]))[:top]]
        for t, srcs in sorted(by_test.items())
    }
    return {"source_to_tests": by_source, "test_to_sources": tests_to_source}


def build_capability_map(ctx: RunContext, with_coverage: bool = True) -> dict[str, Any]:
    profile = ctx.profile
    repo = ensure_clone(profile.repo_url, ctx.repo_dir, profile.base_commit)
    tree = checkout_tree(
        repo, profile.base_commit, ctx.settings.work_dir / "trees" / f"{profile.name}-base"
    )
    inv = ctx.language.inventory(tree, profile)
    cmap: dict[str, Any] = {
        "repo": profile.repo_url,
        "base_commit": profile.base_commit,
        "public_package": profile.public_package,
        "modules": inv["modules"],
        "extension_points": inv["extension_points"],
        "style_notes": profile.style_notes,
        "tests": {"source_to_tests": {}, "test_to_sources": {}},
    }
    if with_coverage:
        cmap["tests"] = ctx.language.test_map(ctx, tree, cmap)
    out = ctx.stage_dir("capability_map")
    write_json(out / "map.json", cmap)
    (out / "map.md").write_text(render_excerpt(cmap), encoding="utf-8")
    return cmap


def load_capability_map(run_dir: Path) -> dict[str, Any]:
    value = read_json(run_dir / "capability_map" / "map.json")
    assert isinstance(value, dict)
    return value


def render_excerpt(
    cmap: dict[str, Any],
    modules: list[str] | None = None,
    max_chars: int = 60_000,
    include_methods: bool = True,
) -> str:
    """Bounded text view of the map for prompts (optionally limited to some modules)."""
    lines = [f"# Capability map: {cmap['repo']} @ {cmap['base_commit'][:12]}", ""]
    ext = cmap["extension_points"]
    lines.append("## Extension points")
    for full, subs in list(ext["base_classes"].items())[:25]:
        lines.append(f"- base class {full} (subclassed by {', '.join(subs[:8])})")
    if ext["overridable_methods"]:
        lines.append("- overridable methods: " + ", ".join(ext["overridable_methods"][:40]))
    if ext["decorator_factories"]:
        lines.append("- decorator factories: " + ", ".join(ext["decorator_factories"][:40]))
    lines.append("")
    lines.append("## Public API by module")
    for mod, entry in cmap["modules"].items():
        if modules is not None and mod not in modules:
            continue
        if entry["private"] and modules is None:
            continue
        tests = cmap["tests"]["source_to_tests"].get(entry["path"], [])
        lines.append(
            f"### {mod} ({entry['path']})" + (f" tests: {', '.join(tests[:4])}" if tests else "")
        )
        if entry["exports"] and mod == cmap["public_package"]:
            lines.append("exports: " + ", ".join(entry["exports"]))
        for cname, cls in entry["classes"].items():
            bases = f"({', '.join(cls['bases'])})" if cls["bases"] else ""
            lines.append(f"- class {cname}{bases}: {cls['doc']}")
            if include_methods:
                for meth in cls["methods"].values():
                    lines.append(f"    - {meth['signature']}")
        for fn in entry["functions"].values():
            lines.append(f"- def {fn['signature']}: {fn['doc']}")
        lines.append("")
    text = "\n".join(lines)
    if len(text) > max_chars:
        text = text[:max_chars] + "\n...[capability map truncated]\n"
    return text
