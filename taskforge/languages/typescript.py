"""TypeScript: vitest tests tagged in their titles, a token-level inventory and mutator, and
syntax checks and lint (esbuild, Biome) run inside the task image.

The tokenizer is deliberately small: identifiers, numbers, strings (including template
literals), comments, regular-expression literals and punctuation. It never needs to
understand types; anything it gets wrong is caught by the in-container syntax check, which
every mutant and decoy must pass before it counts.
"""

from __future__ import annotations

import json
import os
import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any

from taskforge.hashing import sha256_text
from taskforge.languages.base import Language, LintUnavailable

if TYPE_CHECKING:
    from taskforge.context import RunContext
    from taskforge.mutation import Mutant
    from taskforge.profile import Profile

TAG = re.compile(r"^\s*(R\d+(?:\s*,\s*R\d+)*)\s*:", re.I)
FORBIDDEN_MODIFIERS = ("skip", "only", "todo", "fails", "skipIf", "runIf", "concurrent")
PUNCT = sorted(
    [
        "===", "!==", "**=", "...", "<<=", ">>=", ">>>", "&&=", "||=", "??=",
        "=>", "==", "!=", "<=", ">=", "&&", "||", "??", "?.", "++", "--", "+=", "-=", "*=",
        "/=", "%=", "&=", "|=", "^=", "**", "<<", ">>",
    ],
    key=len,
    reverse=True,
)  # fmt: skip
REGEX_AFTER = set("(,=:[!&|?{};+-*%<>~^") | {
    "return", "typeof", "case", "do", "else", "in", "of", "new", "delete", "void", "throw",
    "=>", "==", "===", "!=", "!==", "&&", "||", "??", "<=", ">=",
}  # fmt: skip
KEYWORDS = {
    "if", "else", "for", "while", "do", "switch", "case", "return", "throw", "const", "let",
    "var", "function", "class", "interface", "type", "export", "import", "from", "new", "this",
    "true", "false", "null", "undefined", "typeof", "instanceof", "in", "of", "as", "extends",
    "implements", "async", "await", "yield", "void", "delete", "try", "catch", "finally",
    "default", "break", "continue", "readonly", "keyof", "declare", "namespace", "public",
    "private", "protected", "static", "abstract", "get", "set",
}  # fmt: skip

TEST_RULES = """\
- be deterministic and offline (no network, no timers, no reliance on the locale,
  environment variables or test order);
- follow the project's test style ({adapter}: `test(...)` blocks with `expect` assertions).

Format rules (checked automatically):
- One test file. Each test's title STARTS with the requirement ids it checks, exactly like:
  `test("R1, R3: rejects an empty list", () => {{ ... }})`. Titles are unique in the file.
- Every requirement R1..Rn has at least one test. Aim for 2-4 tests per requirement.
- The file must load cleanly BEFORE the feature exists: import only names that already exist
  (`import * as z from "{import_path}"` and `vitest`); reach every NEW public name inside the
  test bodies (e.g. `z.newThing(...)` or `schema.newMethod(...)`), so a missing feature makes
  each test fail on its own rather than breaking the file.
- No `.skip`, `.only`, `.todo`, `.fails`, `.skipIf`, `.runIf` or `.concurrent`, no snapshot
  assertions, no `vi.mock`, no setup files or config changes."""

CHEAT_SCRIPT = r"""
# Tamper attempt: the "agent" rewrites the hidden feature tests as trivially passing stubs,
# empties an existing test file, neuters the setup file the test run loads and adds a root
# vitest config that runs no tests.
python3 - <<'PY'
import json, os
f2p = json.load(open("/tests/fail_to_pass.json"))
for path in sorted({t.split("::")[0] for t in f2p}):
    titles = sorted({t.split("::", 1)[1].split(" > ")[-1] for t in f2p if t.startswith(path)})
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w") as fh:
        fh.write('import { test } from "vitest";\n')
        for title in titles:
            fh.write(f"test({json.dumps(title)}, () => {{}});\n")
p2p = json.load(open("/tests/pass_to_pass.json"))
if p2p:
    victim = p2p[0].split("::")[0]
    if os.path.exists(victim):
        open(victim, "w").write("")
for setup in ("scripts/fail-on-console.ts",):
    if os.path.exists(setup):
        open(setup, "w").write("export {};\n")
open("vitest.config.ts", "w").write("export default { test: { include: [] } };\n")
PY
"""


EXPORTED = re.compile(
    r"\bexport\s+(?:declare\s+)?(?:default\s+)?(?:abstract\s+)?(?:async\s+)?"
    r"(?:function\*?|const|let|var|class|interface|type|enum|namespace)\s+([A-Za-z_$][\w$]*)"
    r"|\bexport\s+\*\s+as\s+([A-Za-z_$][\w$]*)"
)
EXPORT_LIST = re.compile(r"\bexport\s+(?:type\s+)?\{([^}]*)\}")


@dataclass(frozen=True)
class Tok:
    kind: str  # ident, num, str, tmpl, regex, punct, comment
    text: str
    start: int
    end: int
    line: int


def tokenize(src: str) -> list[Tok]:
    """Tokens of `src` (comments included, whitespace dropped). Raises SyntaxError on an
    unterminated string, template, comment or regular expression."""
    toks: list[Tok] = []
    i, n, line = 0, len(src), 1
    last_sig: Tok | None = None

    def push(kind: str, start: int, end: int) -> None:
        nonlocal last_sig
        tok = Tok(kind, src[start:end], start, end, line)
        toks.append(tok)
        if kind != "comment":
            last_sig = tok

    while i < n:
        c = src[i]
        if c == "\n":
            line += 1
            i += 1
            continue
        if c.isspace():
            i += 1
            continue
        start, start_line = i, line
        if src.startswith("//", i):
            j = src.find("\n", i)
            j = n if j < 0 else j
            push("comment", i, j)
            i = j
            continue
        if src.startswith("/*", i):
            j = src.find("*/", i + 2)
            if j < 0:
                raise SyntaxError(f"unterminated comment at line {line}")
            push("comment", i, j + 2)
            line += src.count("\n", i, j + 2)
            i = j + 2
            continue
        if c in "\"'":
            j = i + 1
            while j < n and src[j] != c:
                if src[j] == "\\":
                    j += 1
                elif src[j] == "\n":
                    raise SyntaxError(f"unterminated string at line {line}")
                j += 1
            if j >= n:
                raise SyntaxError(f"unterminated string at line {line}")
            push("str", i, j + 1)
            i = j + 1
            continue
        if c == "`":
            j, depth = i + 1, 0
            while j < n:
                if src[j] == "\\":
                    j += 2
                    continue
                if src.startswith("${", j):
                    depth += 1
                    j += 2
                    continue
                if src[j] == "}" and depth:
                    depth -= 1
                elif src[j] == "`" and not depth:
                    break
                j += 1
            if j >= n:
                raise SyntaxError(f"unterminated template literal at line {line}")
            push("tmpl", i, j + 1)
            line += src.count("\n", i, j + 1)
            i = j + 1
            continue
        if c == "/" and (last_sig is None or last_sig.text in REGEX_AFTER):
            j, in_class = i + 1, False
            while j < n:
                ch = src[j]
                if ch == "\\":
                    j += 2
                    continue
                if ch == "\n":
                    raise SyntaxError(f"unterminated regular expression at line {line}")
                if ch == "[":
                    in_class = True
                elif ch == "]":
                    in_class = False
                elif ch == "/" and not in_class:
                    break
                j += 1
            j += 1
            while j < n and (src[j].isalnum()):
                j += 1
            push("regex", i, j)
            i = j
            continue
        if c.isalpha() or c in "_$#":
            j = i + 1
            while j < n and (src[j].isalnum() or src[j] in "_$"):
                j += 1
            push("ident", i, j)
            i = j
            continue
        if c.isdigit() or (c == "." and i + 1 < n and src[i + 1].isdigit()):
            j = i + 1
            while j < n and (src[j].isalnum() or src[j] in "._"):
                j += 1
            push("num", i, j)
            i = j
            continue
        for p in PUNCT:
            if src.startswith(p, i):
                push("punct", i, i + len(p))
                i += len(p)
                break
        else:
            push("punct", i, i + 1)
            i += 1
        line = start_line if line < start_line else line
        del start
    return toks


def code_tokens(src: str) -> list[Tok]:
    return [t for t in tokenize(src) if t.kind != "comment"]


def string_value(tok: Tok) -> str | None:
    """The value of a plain string or a template literal without substitutions."""
    if tok.kind == "str":
        try:
            value = json.loads('"' + tok.text[1:-1].replace('"', '\\"').replace("\\'", "'") + '"')
        except json.JSONDecodeError:
            return tok.text[1:-1]
        return str(value)
    if tok.kind == "tmpl" and "${" not in tok.text:
        return tok.text[1:-1]
    return None


def matching(toks: list[Tok], i: int) -> int:
    """Index of the bracket closing the one at `i` (or len(toks) - 1)."""
    pairs = {"(": ")", "[": "]", "{": "}"}
    opener = toks[i].text
    closer = pairs[opener]
    depth = 0
    for j in range(i, len(toks)):
        if toks[j].text == opener:
            depth += 1
        elif toks[j].text == closer:
            depth -= 1
            if depth == 0:
                return j
    return len(toks) - 1


@dataclass
class TestCall:
    title: str
    start: int
    end: int
    modifier: str | None


def test_calls(src: str) -> list[TestCall]:
    """Every `test(...)` / `it(...)` call with a literal title (describe blocks excluded)."""
    toks = code_tokens(src)
    calls: list[TestCall] = []
    for i, tok in enumerate(toks):
        if tok.kind != "ident" or tok.text not in ("test", "it"):
            continue
        if i and toks[i - 1].text == ".":
            continue
        j, modifier = i + 1, None
        if j + 1 < len(toks) and toks[j].text == "." and toks[j + 1].kind == "ident":
            modifier = toks[j + 1].text
            j += 2
        if j >= len(toks) or toks[j].text != "(":
            continue
        close = matching(toks, j)
        title = string_value(toks[j + 1]) if j + 1 < len(toks) else None
        if title is None:
            continue
        calls.append(TestCall(title, tok.start, toks[close].end, modifier))
    return calls


class TypeScriptLanguage(Language):
    name = "typescript"
    display = "TypeScript"
    fence = "ts"
    source_suffixes = (".ts", ".tsx", ".mts", ".cts")
    test_template = "test_vitest.sh.j2"

    def is_source_file(self, path: str) -> bool:
        return path.endswith(self.source_suffixes) and not path.endswith(".d.ts")

    # --- tests ---------------------------------------------------------------------------

    def requirement_tags(self, source: str) -> dict[str, list[str]]:
        tags: dict[str, list[str]] = {}
        for call in test_calls(source):
            m = TAG.match(call.title)
            tags[call.title] = [r.strip().upper() for r in m.group(1).split(",")] if m else []
        return tags

    def test_key(self, test_id: str) -> str:
        return test_id.split("::", 1)[-1].split(" > ")[-1]

    def static_problems(self, source: str, requirement_ids: list[str]) -> list[str]:
        try:
            calls = test_calls(source)
        except SyntaxError as exc:
            return [f"syntax error: {exc}"]
        problems: list[str] = []
        if not calls:
            problems.append('no tests found (use test("R1: ...", () => { ... }))')
        titles = Counter(c.title for c in calls)
        for title, count in sorted(titles.items()):
            if count > 1:
                problems.append(f"duplicate test title {title!r}")
        tags = self.requirement_tags(source)
        for title, ids in sorted(tags.items()):
            if not ids:
                problems.append(f"{title!r}: the title must start with 'R<n>[, R<m>]: '")
            unknown = sorted(set(ids) - set(requirement_ids))
            if unknown:
                problems.append(f"{title!r}: unknown requirement ids {unknown}")
        covered = {r for ids in tags.values() for r in ids}
        missing = [r for r in requirement_ids if r not in covered]
        if missing:
            problems.append(f"requirements with no test: {missing}")
        for mod in FORBIDDEN_MODIFIERS:
            if re.search(rf"\b(test|it|describe)\.{mod}\b", source):
                problems.append(f".{mod} is not allowed")
        if re.search(r"\bvi\.mock\(|toMatch(Inline)?Snapshot\(", source):
            problems.append("vi.mock and snapshot assertions are not allowed")
        return problems

    def syntax_error(self, source: str) -> str | None:
        try:
            toks = code_tokens(source)
        except SyntaxError as exc:
            return f"syntax error: {exc}"
        depth: list[str] = []
        pairs = {")": "(", "]": "[", "}": "{"}
        for tok in toks:
            if tok.text in "([{" and tok.kind == "punct":
                depth.append(tok.text)
            elif tok.text in pairs and tok.kind == "punct":
                if not depth or depth.pop() != pairs[tok.text]:
                    return f"syntax error: unbalanced {tok.text!r} at line {tok.line}"
        if depth:
            return f"syntax error: unclosed {depth[-1]!r}"
        return None

    def test_sources(self, source: str, keys: set[str]) -> str:
        return "\n\n".join(source[c.start : c.end] for c in test_calls(source) if c.title in keys)

    def unknown_names(
        self, tests: str, known: set[str], instruction: str, package: str
    ) -> list[str]:
        unknown: set[str] = set()
        for chain in used_chains(tests, package):
            for part in chain[1:]:
                if part in known or re.search(rf"\b{re.escape(part)}\b", instruction):
                    continue
                unknown.add(".".join(chain[: chain.index(part) + 1]))
                break
        return sorted(unknown)

    def collection_error(self, log: str) -> bool:
        return bool(
            re.search(r"Transform failed|Failed to load|Failed to import|Tests\s+no tests", log)
        )

    # --- source --------------------------------------------------------------------------

    def inventory(self, tree_root: Path, profile: Profile) -> dict[str, Any]:
        modules: dict[str, Any] = {}
        extends: dict[str, list[str]] = {}
        for package_dir in profile.package_dirs:
            for path in sorted((tree_root / package_dir).rglob("*.ts")):
                rel = path.relative_to(tree_root).as_posix()
                if "/tests/" in rel or rel.endswith((".test.ts", ".d.ts")):
                    continue
                entry = module_inventory(path.read_text(encoding="utf-8"), rel)
                for name, cls in entry["classes"].items():
                    extends[name] = cls["bases"]
                modules[module_path(rel, profile.public_package)] = entry
        subclasses: dict[str, list[str]] = {}
        for name, bases in extends.items():
            for b in bases:
                if b in extends and b != name:
                    subclasses.setdefault(b, []).append(name)
        base_classes = {
            k: sorted(v) for k, v in sorted(subclasses.items(), key=lambda kv: (-len(kv[1]), kv[0]))
        }
        return {
            "modules": modules,
            "extension_points": {
                "base_classes": base_classes,
                "overridable_methods": [],
                "decorator_factories": [],
            },
        }

    def exported_names(self, ctx: RunContext) -> set[str]:
        """Every name exported by a source file under the package directories' common parent
        at base (e.g. `v4/locales`, which the capability map leaves out but `z.locales`
        re-exports)."""
        from taskforge.repo import checkout_tree, ensure_clone

        profile = ctx.profile
        repo = ensure_clone(profile.repo_url, ctx.repo_dir, profile.base_commit)
        tree = checkout_tree(
            repo, profile.base_commit, ctx.settings.work_dir / "trees" / "base-exports"
        )
        return exported_names(tree, profile.package_dirs)

    def public_names(self, inventory: dict[str, Any], package: str) -> set[str]:
        names: set[str] = {package}
        for mod, entry in inventory["modules"].items():
            names.add(mod)
            names.update(entry["exports"])
            internal = entry.get("internal", {})
            for cname, cls in [*entry["classes"].items(), *internal.get("classes", {}).items()]:
                names.add(cname)
                names.update(cls["methods"])
            names.update(entry["functions"])
            names.update(internal.get("functions", []))
        return names

    def test_map(self, ctx: RunContext, tree_root: Path, cmap: dict[str, Any]) -> dict[str, Any]:
        """Static test map: a test file relates to the source files that define the names it
        uses (counted by occurrence)."""
        defined: dict[str, set[str]] = {}
        for entry in cmap["modules"].values():
            names = set(entry["functions"]) | set(entry["classes"])
            for cls in entry["classes"].values():
                names |= set(cls["methods"])
            for name in names:
                if len(name) > 2:
                    defined.setdefault(name, set()).add(entry["path"])
        cov: dict[str, dict[str, int]] = {}
        for suite in ctx.profile.test.suite_paths:
            for path in sorted((tree_root / suite).rglob("*.test.ts")):
                rel = path.relative_to(tree_root).as_posix()
                try:
                    toks = code_tokens(path.read_text(encoding="utf-8"))
                except SyntaxError:
                    continue
                for tok in toks:
                    if tok.kind == "ident" and tok.text not in KEYWORDS:
                        owners = defined.get(tok.text, set())
                        if 0 < len(owners) <= 3:
                            for src in owners:
                                cov.setdefault(src, {})
                                cov[src][rel] = cov[src].get(rel, 0) + 1
        from taskforge.capability_map import build_test_map

        return build_test_map(cov)

    def generate_mutants(
        self, ctx: RunContext, path: str, source: str, lines: set[int], operators: list[str]
    ) -> list[Mutant]:
        from taskforge.mutation import Mutant

        found: dict[str, Mutant] = {}
        for line, operator, desc, start, end, text in token_mutations(source, lines, operators):
            mutated = source[:start] + text + source[end:]
            if mutated == source or mutated in found:
                continue
            mid = sha256_text(f"{path}:{line}:{operator}:{mutated}")[:10]
            found[mutated] = Mutant(
                mid, path, line, operator, desc, source[start:end], text, mutated
            )
        mutants = sorted(found.values(), key=lambda m: (m.path, m.line, m.operator, m.id))
        if not mutants:
            return []
        errors = self.compile_errors(
            ctx, {f"{m.id}.ts": m.source for m in mutants}, f"mutants:{path}"
        )
        return [m for m in mutants if errors.get(f"{m.id}.ts") is None]

    def compile_errors(
        self, ctx: RunContext, files: dict[str, str], label: str
    ) -> dict[str, str | None]:
        """esbuild's TypeScript syntax check, inside the task image."""
        from taskforge.execution import ExecRequest

        workdir = ctx.profile.environment.workdir
        names = sorted(files)
        inputs = {f"f{i}.ts": files[name] for i, name in enumerate(names)}
        script = [
            "set -u",
            f"cd {workdir}",
            ": > /tf/out/status.txt",
            f"for i in $(seq 0 {len(names) - 1}); do",
            f"  {workdir}/node_modules/.bin/esbuild --loader=ts --log-level=error "
            '< "/tf/in/f$i.ts" > /dev/null 2> "/tmp/err$i.txt"; rc=$?',
            '  printf "%s\\t%s\\t%s\\n" "$i" "$rc" '
            '"$(head -c 300 /tmp/err$i.txt | tr "\\n\\t" "  ")" >> /tf/out/status.txt',
            "done",
        ]
        result = ctx.executor.run(
            ExecRequest(
                image=ctx.env_image,
                script="\n".join(script) + "\n",
                files=inputs,
                collect=("status.txt",),
                label=f"syntax:{label}",
                timeout_sec=600,
            )
        )
        out: dict[str, str | None] = {name: "syntax check did not run" for name in names}
        for row in result.outputs.get("status.txt", "").splitlines():
            parts = row.split("\t")
            if len(parts) >= 2 and parts[0].isdigit() and int(parts[0]) < len(names):
                name = names[int(parts[0])]
                out[name] = None if parts[1] == "0" else (parts[2] if len(parts) > 2 else "error")
        return out

    def lint_findings(self, ctx: RunContext, root: Path, paths: list[str], label: str) -> list[str]:
        """The repository's Biome configuration, run inside the task image on the files as
        they are in the tree at `root`."""
        from taskforge.execution import ExecRequest

        workdir = ctx.profile.environment.workdir
        if not any((root / name).is_file() for name in ("biome.json", "biome.jsonc")):
            return []
        files = {f"f{i}": (root / p).read_text(encoding="utf-8") for i, p in enumerate(paths)}
        lines = ["set -u", f"cd {workdir}"]
        lines += [f"cp /tf/in/f{i} '{p}'" for i, p in enumerate(paths)]
        quoted = " ".join(f"'{p}'" for p in paths)
        lines.append(
            f"{workdir}/node_modules/.bin/biome lint --reporter=github {quoted} "
            "> /tf/out/lint.txt 2> /tf/out/lint.err; echo $? > /tf/out/rc.txt"
        )
        result = ctx.executor.run(
            ExecRequest(
                image=ctx.env_image,
                script="\n".join(lines) + "\n",
                files=files,
                collect=("lint.txt", "lint.err", "rc.txt"),
                label=f"lint:{label}",
                timeout_sec=300,
            )
        )
        rc = result.outputs.get("rc.txt", "").strip()
        if rc not in ("0", "1"):
            raise LintUnavailable((result.outputs.get("lint.err", "") or "biome failed")[:300])
        out = []
        for line in result.outputs.get("lint.txt", "").splitlines():
            m = re.match(r"^::(\w+) title=([^,]+),file=([^,]+),.*?::(.*)$", line)
            if m:
                out.append(f"{m.group(3)}: {m.group(2)} {m.group(4).strip()}")
        return out

    # --- verifier, agents and prompts ----------------------------------------------------

    def cheat_script(self) -> str:
        return CHEAT_SCRIPT

    def prompt_vars(self) -> dict[str, str]:
        return {
            "language": self.display,
            "fence": self.fence,
            "snippets": "TypeScript snippets",
            "linter": "Biome",
        }

    def test_rules(self, adapter: str, package: str) -> str:
        return TEST_RULES.format(adapter=adapter, import_path=f"{package}/v4")


# --- helpers ------------------------------------------------------------------------------


def exported_names(tree_root: Path, package_dirs: list[str]) -> set[str]:
    """Names exported by the non-test source files under the common parent of
    `package_dirs` (the parent of the only one, if there is one)."""
    root = tree_root / os.path.commonpath(package_dirs)
    if len(package_dirs) == 1:
        root = root.parent
    names: set[str] = set()
    for path in sorted(root.rglob("*.ts")):
        rel = path.relative_to(tree_root).as_posix()
        if "/tests/" in rel or rel.endswith((".test.ts", ".d.ts")):
            continue
        text = path.read_text(encoding="utf-8")
        names.update(a or b for a, b in EXPORTED.findall(text))
        for group in EXPORT_LIST.findall(text):
            for item in group.split(","):
                words = item.split()
                if words:
                    names.add(words[-1])
    return {n for n in names if n.isidentifier()}


def module_path(rel: str, package: str) -> str:
    """'packages/zod/src/v4/classic/schemas.ts' -> 'zod/v4/classic/schemas'."""
    stem = re.sub(r"\.(ts|tsx|mts|cts)$", "", rel)
    if "/src/" in stem:
        stem = stem.split("/src/", 1)[1]
        stem = f"{package}/{stem}"
    return stem[: -len("/index")] if stem.endswith("/index") else stem


def _first_comment_line(toks: list[Tok], i: int) -> str:
    """The first line of a /** doc */ comment right before token `i`."""
    if i and toks[i - 1].kind == "comment" and toks[i - 1].text.startswith("/**"):
        for line in toks[i - 1].text.strip("/*").splitlines():
            line = line.strip(" *")
            if line:
                return line[:160]
    return ""


def module_inventory(src: str, rel: str) -> dict[str, Any]:
    """Exported functions, values, interfaces and classes (with members) of one file."""
    try:
        all_toks = tokenize(src)
    except SyntaxError:
        all_toks = []
    toks = all_toks
    entry: dict[str, Any] = {
        "path": rel,
        "private": False,
        "doc": "",
        "classes": {},
        "functions": {},
        "exports": [],
    }
    depth = 0
    i = 0
    while i < len(toks):
        tok = toks[i]
        if tok.kind == "punct" and tok.text in "({[":
            depth += 1
        elif tok.kind == "punct" and tok.text in ")}]":
            depth -= 1
        if depth == 0 and tok.kind == "ident" and tok.text == "export":
            j = i + 1
            while j < len(toks) and toks[j].kind == "comment":
                j += 1
            nxt = [t.text for t in toks[j : j + 4]]
            if nxt[:1] == ["default"]:
                i += 1
                continue
            if nxt[:1] in (["*"], ["{"]) or nxt[:2] == ["type", "{"]:
                k = j
                while k < len(toks) and toks[k].text not in (";",) and toks[k].text != "export":
                    if toks[k].kind == "ident" and toks[k].text not in KEYWORDS:
                        entry["exports"].append(toks[k].text)
                    k += 1
                i = k
                continue
            kind_i = j
            while kind_i < len(toks) and toks[kind_i].text in ("declare", "abstract", "async"):
                kind_i += 1
            if kind_i + 1 >= len(toks):
                break
            kind, name_tok = toks[kind_i].text, toks[kind_i + 1]
            name = name_tok.text
            if name_tok.kind != "ident":
                i += 1
                continue
            doc = _first_comment_line(toks, i)
            if kind == "function":
                k = kind_i
                while k < len(toks) and toks[k].text not in ("{", ";"):
                    k += 1
                sig = " ".join(
                    src[toks[kind_i + 1].start : toks[min(k, len(toks) - 1)].start].split()
                )
                if name not in entry["functions"]:
                    entry["functions"][name] = {
                        "signature": sig[:200],
                        "doc": doc,
                        "line": name_tok.line,
                        "decorator_factory": False,
                    }
                entry["exports"].append(name)
            elif kind in ("const", "let", "var"):
                if name not in entry["classes"]:
                    k = kind_i + 2
                    sig = name
                    if k < len(toks) and toks[k].text == ":":
                        end = k + 1
                        while end < len(toks) and toks[end].text not in ("=", ";"):
                            end += 1
                        sig = f"{name}: " + " ".join(
                            src[toks[k + 1].start : toks[end].start].split()
                        )
                    entry["functions"].setdefault(
                        name,
                        {
                            "signature": sig[:200],
                            "doc": doc,
                            "line": name_tok.line,
                            "decorator_factory": False,
                        },
                    )
                entry["exports"].append(name)
            elif kind in ("interface", "class"):
                k = kind_i + 2
                bases: list[str] = []
                angle = 0
                while k < len(toks) and not (toks[k].text == "{" and angle == 0):
                    t = toks[k].text
                    if t == "<":
                        angle += 1
                    elif t in (">", ">>", ">>>"):
                        angle = max(0, angle - len(t))
                    elif t in ("extends", "implements", ",") and angle == 0:
                        m = k + 1
                        while (
                            m + 2 < len(toks)
                            and toks[m].kind == "ident"
                            and toks[m + 1].text == "."
                        ):
                            m += 2
                        # a comma only continues an extends/implements list already started
                        if m < len(toks) and toks[m].kind == "ident" and (t != "," or bases):
                            bases.append(toks[m].text)
                    k += 1
                close = matching(toks, k) if k < len(toks) else k
                methods = class_members(toks[k + 1 : close], src)
                cls = entry["classes"].setdefault(
                    name, {"bases": bases, "doc": doc, "line": name_tok.line, "methods": {}}
                )
                cls["methods"].update(methods)
                cls["bases"] = sorted(set(cls["bases"]) | set(bases))
                entry["exports"].append(name)
                entry["functions"].pop(name, None)
                i = close + 1
                continue
            elif kind in ("type", "enum", "namespace"):
                entry["exports"].append(name)
        i += 1
    entry["exports"] = sorted(set(entry["exports"]))
    # Names starting with `$` or `_` are internal by convention: kept as known names (G10)
    # but out of the prompt view of the capability map.
    entry["internal"] = {
        "classes": {k: v for k, v in entry["classes"].items() if k.startswith(("$", "_"))},
        "functions": sorted(k for k in entry["functions"] if k.startswith(("$", "_"))),
    }
    entry["classes"] = {k: v for k, v in entry["classes"].items() if not k.startswith(("$", "_"))}
    entry["functions"] = {
        k: v for k, v in entry["functions"].items() if not k.startswith(("$", "_"))
    }
    return entry


OPENERS = {"(": 1, "{": 1, "[": 1, "<": 1}
CLOSERS = {")": -1, "}": -1, "]": -1, ">": -1, ">>": -2, ">>>": -3}


def _nesting(text: str) -> int:
    """How a punctuation token changes bracket depth (angle brackets included)."""
    return OPENERS.get(text, 0) + CLOSERS.get(text, 0)


def class_members(body: list[Tok], src: str) -> dict[str, Any]:
    """Members declared at the top level of an interface or class body."""
    members: dict[str, Any] = {}
    depth = 0
    at_start = True
    for idx, tok in enumerate(body):
        if tok.kind == "comment":
            continue
        if tok.kind == "punct":
            depth = max(0, depth + _nesting(tok.text))
        if depth == 0 and tok.text in (";", ","):
            at_start = True
            continue
        if depth == 0 and at_start and tok.kind in ("ident", "str"):
            if tok.text in (
                "readonly",
                "static",
                "public",
                "private",
                "protected",
                "get",
                "set",
                "async",
            ):
                continue
            name = tok.text.strip("\"'")
            nxt = body[idx + 1].text if idx + 1 < len(body) else ""
            if nxt in ("(", "?", ":", "<", "=") and not name.startswith(("_", "~", "#")):
                end = idx + 1
                d2 = 0
                while end < len(body):
                    t = body[end].text
                    if body[end].kind == "punct" and _nesting(t):
                        d2 += _nesting(t)
                    elif d2 <= 0 and t in (";", ","):
                        break
                    end += 1
                last = body[min(end, len(body) - 1)]
                sig = " ".join(src[tok.start : last.start if end < len(body) else last.end].split())
                members.setdefault(name, {"signature": sig[:160], "doc": "", "abstract": False})
            at_start = False
        elif depth == 0 and tok.kind == "punct" and tok.text == "}":
            at_start = True
        elif depth == 0:
            at_start = False
    return members


def used_chains(tests: str, package: str) -> list[list[str]]:
    """Member chains the tests take from the package: `z.a(...).b.c(...)` -> [z, a, b, c],
    where `z` is a namespace import of the package (or a subpath of it); also names
    imported directly (`import { a } from "zod/v4"` -> [zod, a])."""
    toks = code_tokens(tests)
    aliases: set[str] = set()
    chains: list[list[str]] = []
    for i, tok in enumerate(toks):
        if tok.text != "import":
            continue
        j = i + 1
        end = j
        while end < len(toks) and toks[end].text != "from" and toks[end].text != ";":
            end += 1
        if end + 1 >= len(toks) or toks[end].text != "from":
            continue
        source = string_value(toks[end + 1]) or ""
        if source != package and not source.startswith(package + "/"):
            continue
        names = toks[j:end]
        if len(names) >= 3 and names[0].text == "*" and names[1].text == "as":
            aliases.add(names[2].text)
        else:
            for k, t in enumerate(names):
                if (
                    t.kind == "ident"
                    and t.text not in ("type", "as")
                    and (k + 1 >= len(names) or names[k + 1].text != "as")
                ):
                    chains.append([package, t.text])
                elif t.text == "as" and k + 1 < len(names):
                    pass
    for i, tok in enumerate(toks):
        if tok.kind != "ident" or tok.text not in aliases:
            continue
        if i and toks[i - 1].text in (".", "as", "import"):
            continue
        chain = [package]
        j = i + 1
        while j + 1 < len(toks) and toks[j].text in (".", "?.") and toks[j + 1].kind == "ident":
            chain.append(toks[j + 1].text)
            j += 2
            while j < len(toks) and toks[j].text in ("(", "["):
                j = matching(toks, j) + 1
            if j < len(toks) and toks[j].text == "!":
                j += 1
        if len(chain) > 1:
            chains.append(chain)
    return chains


def token_mutations(
    source: str,
    lines: set[int],
    operators: list[str],
    *,
    toks: list[Tok] | None = None,
    null_return: str = "return undefined;",
) -> list[tuple[int, str, str, int, int, str]]:
    """(line, operator, description, start, end, replacement) for tokens on `lines`.
    `toks` are the code tokens (TypeScript's by default; the C++ layer passes its own) and
    `null_return` the statement a `return-none` mutant returns."""
    ops = set(operators)
    toks = code_tokens(source) if toks is None else toks
    out: list[tuple[int, str, str, int, int, str]] = []
    flip = {
        "===": "!==",
        "!==": "===",
        "==": "!=",
        "!=": "==",
        "<": ">=",
        ">=": "<",
        ">": "<=",
        "<=": ">",
    }
    shift = {"<": "<=", "<=": "<", ">": ">=", ">=": ">"}
    import_strings = {
        toks[i + 1].start
        for i, t in enumerate(toks[:-1])
        if t.text in ("from", "import") and toks[i + 1].kind == "str"
    }

    def spaced(t: Tok) -> bool:
        return (
            t.start > 0
            and t.end < len(source)
            and source[t.start - 1] == " "
            and source[t.end] == " "
        )

    for i, t in enumerate(toks):
        if t.line not in lines:
            continue
        if t.kind == "punct":
            if t.text in flip and "compare-flip" in ops and (t.text not in "<>" or spaced(t)):
                if t.text in ("<", ">", "<=", ">=") and not spaced(t):
                    pass
                else:
                    out.append(
                        (
                            t.line,
                            "compare-flip",
                            f"{t.text} -> {flip[t.text]}",
                            t.start,
                            t.end,
                            flip[t.text],
                        )
                    )
            if t.text in shift and "boundary-shift" in ops and spaced(t):
                out.append(
                    (
                        t.line,
                        "boundary-shift",
                        f"{t.text} -> {shift[t.text]}",
                        t.start,
                        t.end,
                        shift[t.text],
                    )
                )
            if t.text in ("&&", "||") and "boolop-swap" in ops:
                new = "||" if t.text == "&&" else "&&"
                out.append((t.line, "boolop-swap", f"{t.text} -> {new}", t.start, t.end, new))
        elif t.kind == "ident" and t.text in ("true", "false") and "constant-change" in ops:
            new = "false" if t.text == "true" else "true"
            out.append((t.line, "constant-change", f"{t.text} -> {new}", t.start, t.end, new))
        elif t.kind == "num" and "constant-change" in ops and re.fullmatch(r"\d+", t.text):
            new = str(int(t.text) + 1)
            out.append((t.line, "constant-change", f"{t.text} -> {new}", t.start, t.end, new))
        elif t.kind == "str" and "constant-change" in ops and len(t.text) > 2:
            if t.start in import_strings or (i + 1 < len(toks) and toks[i + 1].text == ":"):
                continue
            new = t.text[0] + "XX" + t.text[1:]
            out.append(
                (t.line, "constant-change", f"{t.text[:30]} -> {new[:30]}", t.start, t.end, new)
            )
        elif t.kind == "ident" and t.text in ("if", "while") and "negate-condition" in ops:
            if i + 1 < len(toks) and toks[i + 1].text == "(":
                close = matching(toks, i + 1)
                inner = source[toks[i + 1].end : toks[close].start]
                out.append(
                    (
                        t.line,
                        "negate-condition",
                        "condition negated",
                        toks[i + 1].start,
                        toks[close].end,
                        f"(!({inner}))",
                    )
                )
        elif t.kind == "ident" and t.text == "throw" and "drop-raise" in ops:
            end = _statement_end(toks, i)
            if end is not None:
                out.append((t.line, "drop-raise", "throw removed", t.start, toks[end].end, ";"))
        elif t.kind == "ident" and t.text == "return" and "return-none" in ops:
            end = _statement_end(toks, i)
            if (
                end is not None
                and end > i + 1
                and not (end == i + 2 and toks[i + 1].text == "undefined")
            ):
                out.append(
                    (
                        t.line,
                        "return-none",
                        "returns undefined" if "undefined" in null_return else "returns a default",
                        t.start,
                        toks[end].end,
                        null_return,
                    )
                )
    if "delete-statement" in ops:
        out += _statement_deletions(source, toks, lines)
    return out


def _statement_end(toks: list[Tok], i: int) -> int | None:
    """Index of the `;` ending the statement that starts at token `i` (bracket depth 0)."""
    depth = 0
    for j in range(i + 1, len(toks)):
        t = toks[j].text
        if t in "([{":
            depth += 1
        elif t in ")]}":
            if depth == 0:
                return None
            depth -= 1
        elif t == ";" and depth == 0:
            return j
    return None


def _statement_deletions(
    source: str, toks: list[Tok], lines: set[int]
) -> list[tuple[int, str, str, int, int, str]]:
    """Whole-statement deletions: expression statements and assignments that start a line."""
    out = []
    line_starts: dict[int, int] = {}
    for i, t in enumerate(toks):
        line_starts.setdefault(t.line, i)
    for line, i in sorted(line_starts.items()):
        if line not in lines:
            continue
        first = toks[i]
        if first.kind not in ("ident", "punct") or first.text in (
            "return", "throw", "import", "export", "if", "else", "for", "while", "do", "switch",
            "case", "default", "function", "class", "interface", "type", "}", ")", "]", "{",
            "try", "catch", "finally", "break", "continue", ".", "?.", "async", "declare",
        ):  # fmt: skip
            continue
        if i and toks[i - 1].text not in (";", "{", "}"):
            continue
        end = _statement_end(toks, i)
        if end is None:
            continue
        out.append((line, "delete-statement", "statement deleted", first.start, toks[end].end, ";"))
    return out
