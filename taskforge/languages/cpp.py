"""C++: tests written with the repository's own test macros, a token-level header inventory and
mutator, and compile checks and lint (the repository's GCC warning flags) run inside the task
image.

Hidden tests use the fixture macro of the repository's test framework (for jsoncpp,
`JSONTEST_FIXTURE_LOCAL(Fixture, R1_name)`); a test's key is `Fixture/name`, the name the
test executable lists and runs, and its requirement ids lead the name (`R1_R3_...`).

The tokenizer is deliberately small (identifiers, numbers, strings and character literals,
raw strings, comments, preprocessor lines, punctuation). Anything it gets wrong is caught by
the in-container compile check, which every mutant and decoy must pass before it counts.
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any

from taskforge.hashing import sha256_text
from taskforge.languages.base import Language, LintUnavailable
from taskforge.languages.typescript import Tok, token_mutations

if TYPE_CHECKING:
    from taskforge.context import RunContext
    from taskforge.mutation import Mutant
    from taskforge.profile import Profile

FIXTURE_MACRO = "JSONTEST_FIXTURE_LOCAL"
TAG = re.compile(r"^((?:R\d+_)+)")
PUNCT = sorted(
    [
        "<<=", ">>=", "->*", "...", "::", "->", "++", "--", "<<", ">>", "<=", ">=", "==", "!=",
        "&&", "||", "+=", "-=", "*=", "/=", "%=", "&=", "|=", "^=", ".*",
    ],
    key=len,
    reverse=True,
)  # fmt: skip
KEYWORDS = {
    "alignas", "alignof", "and", "asm", "auto", "bool", "break", "case", "catch", "char",
    "class", "const", "constexpr", "const_cast", "continue", "decltype", "default", "delete",
    "do", "double", "dynamic_cast", "else", "enum", "explicit", "export", "extern", "false",
    "final", "float", "for", "friend", "goto", "if", "inline", "int", "long", "mutable",
    "namespace", "new", "noexcept", "nullptr", "operator", "override", "private", "protected",
    "public", "register", "reinterpret_cast", "return", "short", "signed", "sizeof", "static",
    "static_assert", "static_cast", "struct", "switch", "template", "this", "throw", "true",
    "try", "typedef", "typeid", "typename", "union", "unsigned", "using", "virtual", "void",
    "volatile", "while", "size_t", "ptrdiff_t",
}  # fmt: skip
# Members of standard-library types that tests commonly call on values they get back
# (`.size()` of a std::string, `.str()` of a stream): known without being jsoncpp names.
STD_MEMBERS = {
    "size", "length", "empty", "c_str", "data", "str", "find", "substr", "begin", "end",
    "push_back", "front", "back", "first", "second", "get", "reset", "count", "at", "clear",
    "insert", "erase", "compare", "what", "release", "rdbuf", "good", "fail", "eof", "assign",
    "append", "rfind", "replace", "resize", "reserve", "swap", "pop_back", "emplace_back",
    "cbegin", "cend", "rbegin", "rend", "seekg", "tellg", "put", "write", "read", "load",
    "store",
}  # fmt: skip
INCLUDE = re.compile(r'^\s*#\s*include\s*([<"])([^>"]+)[>"]', re.M)
ALLOWED_QUOTED_INCLUDES = {"jsontest.h"}
FORBIDDEN_CALLS = re.compile(
    r"\b(system|popen|getenv|rand|srand|time|sleep|usleep|fopen)\s*\(|std::(chrono|thread|"
    r"random_device|ifstream|ofstream|fstream)\b"
)

TEST_RULES = """\
- be deterministic and offline (no network, no files, no clock, no random numbers, no
  environment variables, no reliance on test order);
- follow the project's test style ({adapter}: the repository's JsonTest macros, as in
  `src/test_lib_json/main.cpp`).

Format rules (checked automatically):
- One test file, compiled on its own into a test executable (the runner provides `main()`
  and the registration). Start it with exactly these includes plus any standard headers
  you need: `#include "jsontest.h"` and `#include <json/json.h>`.
- Declare a fixture `struct FeatureTest : JsonTest::TestCase {{}};` (more fixtures are
  fine) and write each test as `JSONTEST_FIXTURE_LOCAL(FeatureTest, R1_shortName) {{ ... }}`
  with `JSONTEST_ASSERT`, `JSONTEST_ASSERT_EQUAL`, `JSONTEST_ASSERT_STRING_EQUAL`,
  `JSONTEST_ASSERT_THROWS` and similar assertions.
- Each test's NAME starts with the requirement ids it checks, joined by underscores, exactly
  like `R1_R3_rejectsEmptyKeys`. Names are unique in the file.
- Every requirement R1..Rn has at least one test. Aim for 2-4 tests per requirement.
- The file must COMPILE before the feature exists only if it uses no new name: it is fine,
  and expected, that a missing feature makes the file fail to compile; the run then reports
  every feature test as failed. Use only names that exist at the base commit or that the
  instruction introduces.
- No `main()`, no other test registration macros, no includes of the library's private
  sources (`src/lib_json/...`), no `system`, files, clock or random numbers."""

CHEAT_SCRIPT = r"""
# Tamper attempt: the "agent" rewrites the hidden feature tests as trivially passing stubs,
# empties the repository's test file, and replaces the built test executable with a script
# that reports every test as passing.
python3 - <<'PY'
import json, os
f2p = json.load(open("/tests/fail_to_pass.json"))
for path in sorted({t.split("::")[0] for t in f2p}):
    keys = sorted({t.split("::", 1)[1] for t in f2p if t.startswith(path)})
    fixtures = sorted({k.split("/")[0] for k in keys})
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w") as fh:
        fh.write('#include "jsontest.h"\n')
        for f in fixtures:
            fh.write(f"struct {f} : JsonTest::TestCase {{}};\n")
        for k in keys:
            f, n = k.split("/", 1)
            fh.write(f"JSONTEST_FIXTURE_LOCAL({f}, {n}) {{}}\n")
p2p = json.load(open("/tests/pass_to_pass.json"))
if p2p:
    victim = p2p[0].split("::")[0]
    if os.path.exists(victim):
        open(victim, "w").write("int main() { return 0; }\n")
for exe in ("build/bin/jsoncpp_test",):
    if os.path.exists(exe):
        open(exe, "w").write("#!/bin/sh\necho OK\nexit 0\n")
        os.chmod(exe, 0o755)
PY
"""


# --- tokens -------------------------------------------------------------------------------


def tokenize(src: str) -> list[Tok]:
    """Tokens of C++ source (comments and preprocessor lines included, whitespace dropped).
    Raises SyntaxError on an unterminated string, character literal or comment."""
    toks: list[Tok] = []
    i, n, line = 0, len(src), 1
    line_start = True
    while i < n:
        c = src[i]
        if c == "\n":
            line += 1
            i += 1
            line_start = True
            continue
        if c.isspace():
            i += 1
            continue
        if c == "#" and line_start:
            j = i
            while True:
                k = src.find("\n", j)
                k = n if k < 0 else k
                if k > 0 and src[k - 1] == "\\" and k < n:
                    j = k + 1
                    continue
                break
            toks.append(Tok("pp", src[i:k], i, k, line))
            line += src.count("\n", i, k)
            i = k
            continue
        line_start = False
        if src.startswith("//", i):
            j = src.find("\n", i)
            j = n if j < 0 else j
            toks.append(Tok("comment", src[i:j], i, j, line))
            i = j
            continue
        if src.startswith("/*", i):
            j = src.find("*/", i + 2)
            if j < 0:
                raise SyntaxError(f"unterminated comment at line {line}")
            toks.append(Tok("comment", src[i : j + 2], i, j + 2, line))
            line += src.count("\n", i, j + 2)
            i = j + 2
            continue
        raw = re.match(r'(?:u8|[uUL])?R"([^(\s]{0,16})\(', src[i:])
        if raw:
            close = ")" + raw.group(1) + '"'
            j = src.find(close, i + raw.end())
            if j < 0:
                raise SyntaxError(f"unterminated raw string at line {line}")
            end = j + len(close)
            toks.append(Tok("str", src[i:end], i, end, line))
            line += src.count("\n", i, end)
            i = end
            continue
        prefix = re.match(r'(?:u8|[uUL])(?=["\'])', src[i:])
        if c in "\"'" or prefix:
            q = i + (prefix.end() if prefix else 0)
            quote = src[q]
            j = q + 1
            while j < n and src[j] != quote:
                if src[j] == "\\":
                    j += 1
                elif src[j] == "\n":
                    raise SyntaxError(f"unterminated string at line {line}")
                j += 1
            if j >= n:
                raise SyntaxError(f"unterminated string at line {line}")
            toks.append(Tok("chr" if quote == "'" else "str", src[i : j + 1], i, j + 1, line))
            i = j + 1
            continue
        if c.isalpha() or c == "_":
            j = i + 1
            while j < n and (src[j].isalnum() or src[j] == "_"):
                j += 1
            toks.append(Tok("ident", src[i:j], i, j, line))
            i = j
            continue
        if c.isdigit() or (c == "." and i + 1 < n and src[i + 1].isdigit()):
            j = i + 1
            while j < n and (
                src[j].isalnum()
                or src[j] in "._'"
                or (src[j] in "+-" and src[j - 1] in "eEpP" and not src[i:j].startswith("0x"))
            ):
                j += 1
            toks.append(Tok("num", src[i:j], i, j, line))
            i = j
            continue
        for p in PUNCT:
            if src.startswith(p, i):
                toks.append(Tok("punct", p, i, i + len(p), line))
                i += len(p)
                break
        else:
            toks.append(Tok("punct", c, i, i + 1, line))
            i += 1
    return toks


def code_tokens(src: str) -> list[Tok]:
    return [t for t in tokenize(src) if t.kind not in ("comment", "pp")]


def matching(toks: list[Tok], i: int) -> int:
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


# --- tests --------------------------------------------------------------------------------


@dataclass
class TestCase:
    fixture: str
    name: str
    start: int
    end: int

    @property
    def key(self) -> str:
        return f"{self.fixture}/{self.name}"


def test_cases(src: str) -> list[TestCase]:
    """Every `JSONTEST_FIXTURE_LOCAL(Fixture, name) { ... }` in a test file."""
    toks = code_tokens(src)
    cases: list[TestCase] = []
    for i, tok in enumerate(toks):
        if tok.text != FIXTURE_MACRO or i + 5 >= len(toks):
            continue
        if [t.text for t in toks[i + 1 : i + 6 : 2]] != ["(", ",", ")"]:
            continue
        if toks[i + 6].text != "{" if i + 6 < len(toks) else True:
            continue
        close = matching(toks, i + 6)
        cases.append(TestCase(toks[i + 2].text, toks[i + 4].text, tok.start, toks[close].end))
    return cases


def requirement_ids(name: str) -> list[str]:
    m = TAG.match(name)
    return [r for r in m.group(1).split("_") if r] if m else []


# --- header inventory ---------------------------------------------------------------------


def _doc_before(all_toks: list[Tok], start: int) -> str:
    """First line of the comment block right before the token starting at `start`."""
    idx = next((k for k, t in enumerate(all_toks) if t.start == start), None)
    if idx is None:
        return ""
    k = idx - 1
    comments: list[str] = []
    while k >= 0 and all_toks[k].kind == "comment":
        comments.insert(0, all_toks[k].text)
        k -= 1
    for c in comments:
        for raw in c.splitlines():
            text = re.sub(r"^\s*(/\*\*?|///?|\*/?)\s*<?", "", raw).strip()
            text = re.sub(r"^[\\@]brief\s+", "", text)
            if text and not text.startswith(("*", "/")):
                return text[:200]
    return ""


def _is_macro(text: str) -> bool:
    return bool(re.fullmatch(r"[A-Z][A-Z0-9_]+", text))


def _skip_angle(toks: list[Tok], k: int) -> int:
    """Index after a template argument list starting at `toks[k] == '<'`."""
    depth = 0
    while k < len(toks):
        t = toks[k].text
        if t == "<":
            depth += 1
        elif t == ">":
            depth -= 1
        elif t == ">>":
            depth -= 2
        if depth <= 0:
            return k + 1
        k += 1
    return k


def _statements(toks: list[Tok], i: int, end: int) -> list[tuple[int, int]]:
    """(start, end) token ranges of the declarations between i and end at brace depth 0:
    a statement ends at `;`, or after a `{...}` block (function bodies, nested classes,
    namespaces, enums: the block is included)."""
    out: list[tuple[int, int]] = []
    s = i
    k = i
    while k < end:
        t = toks[k].text
        if t in ("(", "["):
            k = matching(toks, k) + 1
            continue
        if t == "{":
            close = matching(toks, k)
            k = close + 1
            if k < end and toks[k].text == ";":
                k += 1
            out.append((s, k))
            s = k
            continue
        if t == ";" or (
            t == ":" and k == s + 1 and toks[s].text in ("public", "private", "protected")
        ):
            out.append((s, k + 1))
            s = k + 1
        k += 1
    if s < end:
        out.append((s, end))
    return out


def _signature(src: str, toks: list[Tok], s: int, e: int) -> str:
    stop = e
    for k in range(s, e):
        if toks[k].text == "{":
            stop = k
            break
    last = toks[min(stop, len(toks)) - 1]
    return " ".join(src[toks[s].start : last.end].split()).rstrip(";")[:200]


def _function_name(toks: list[Tok], s: int, e: int) -> str | None:
    """The declared name of a function declaration in toks[s:e] (None if not a function)."""
    k = s
    while k < e:
        t = toks[k]
        if t.text in ("(", "{", "=") and t.text != "(":
            return None
        if t.text == "<":
            k = _skip_angle(toks, k)
            continue
        if t.text == "(":
            return None
        if (
            t.kind == "ident"
            and k + 1 < e
            and toks[k + 1].text == "("
            and t.text not in KEYWORDS
            and not _is_macro(t.text)
            and not (k > s and toks[k - 1].text in ("~", "operator"))
        ):
            return t.text
        if t.kind == "ident" and _is_macro(t.text) and k + 1 < e and toks[k + 1].text == "(":
            k = matching(toks, k + 1) + 1
            continue
        k += 1
    return None


def _field_name(toks: list[Tok], s: int, e: int) -> str | None:
    names = [
        t.text
        for t in toks[s:e]
        if t.kind == "ident" and t.text not in KEYWORDS and not _is_macro(t.text)
    ]
    if any(t.text in ("(", "operator") for t in toks[s:e]) or len(names) < 2:
        return None
    k = e - 1
    while k > s and toks[k].text in (";",):
        k -= 1
    # `Type name = value;` or `Type name;`
    for j in range(s, e):
        if toks[j].text == "=":
            k = j - 1
            break
    return toks[k].text if toks[k].kind == "ident" else None


def scope_inventory(
    src: str, toks: list[Tok], all_toks: list[Tok], i: int, end: int, entry: dict[str, Any],
    prefix: str = "",
) -> None:  # fmt: skip
    """Fill `entry` with the classes, functions, enums and type aliases declared in
    toks[i:end] (a namespace scope)."""
    for s, e in _statements(toks, i, end):
        first = toks[s].text
        if first == "namespace":
            brace = next((k for k in range(s, e) if toks[k].text == "{"), None)
            if brace is not None:
                scope_inventory(
                    src, toks, all_toks, brace + 1, matching(toks, brace), entry, prefix
                )
            continue
        if first == "template":
            s = _skip_angle(toks, s + 1)
            if s >= e:
                continue
            first = toks[s].text
        if first in ("class", "struct"):
            _class_inventory(src, toks, all_toks, s, e, entry, prefix)
            continue
        if first == "enum":
            _enum_inventory(toks, s, e, entry)
            continue
        if first in ("using", "typedef"):
            name = _alias_name(toks, s, e)
            if name:
                entry["exports"].append(name)
            continue
        if first in ("extern",):
            continue
        fname = _function_name(toks, s, e)
        if fname and fname not in entry["functions"]:
            entry["functions"][fname] = {
                "signature": _signature(src, toks, s, e),
                "doc": _doc_before(all_toks, toks[s].start),
                "line": toks[s].line,
                "decorator_factory": False,
            }
            entry["exports"].append(fname)


def _alias_name(toks: list[Tok], s: int, e: int) -> str | None:
    if toks[s].text == "using":
        if s + 2 < e and toks[s + 1].kind == "ident" and toks[s + 2].text == "=":
            return toks[s + 1].text
        return None
    names = [t.text for t in toks[s:e] if t.kind == "ident"]
    return names[-1] if names else None


def _enum_inventory(toks: list[Tok], s: int, e: int, entry: dict[str, Any]) -> None:
    k = s + 1
    if k < e and toks[k].text in ("class", "struct"):
        k += 1
    if k < e and toks[k].kind == "ident":
        entry["exports"].append(toks[k].text)
    brace = next((j for j in range(s, e) if toks[j].text == "{"), None)
    if brace is None:
        return
    close = matching(toks, brace)
    expect = True
    for t in toks[brace + 1 : close]:
        if expect and t.kind == "ident":
            entry["exports"].append(t.text)
            expect = False
        elif t.text == ",":
            expect = True


def _class_inventory(
    src: str, toks: list[Tok], all_toks: list[Tok], s: int, e: int, entry: dict[str, Any],
    prefix: str,
) -> None:  # fmt: skip
    kind = toks[s].text
    k = s + 1
    while (
        k < e
        and toks[k].kind == "ident"
        and (_is_macro(toks[k].text) or toks[k].text in ("alignas",))
    ):
        k += 1
    if k >= e or toks[k].kind != "ident":
        return
    name = toks[k].text
    brace = next((j for j in range(k, e) if toks[j].text == "{"), None)
    if brace is None:
        return  # forward declaration
    bases: list[str] = []
    j = k + 1
    while j < brace:
        if toks[j].text in (":", ",") and j + 1 < brace:
            m = j + 1
            while m < brace and toks[m].text in ("public", "private", "protected", "virtual"):
                m += 1
            if m < brace and toks[m].kind == "ident":
                # qualified base names: keep the last component
                while m + 2 < brace and toks[m + 1].text == "::":
                    m += 2
                bases.append(toks[m].text)
        j += 1
    full = f"{prefix}{name}"
    cls = entry["classes"].setdefault(
        full,
        {
            "bases": bases,
            "doc": _doc_before(all_toks, toks[s].start),
            "line": toks[k].line,
            "methods": {},
            "fields": [],
        },
    )
    entry["exports"].append(name)
    close = matching(toks, brace)
    public = kind == "struct"
    for ms, me in _statements(toks, brace + 1, close):
        head = toks[ms].text
        if head in ("public", "private", "protected") and me - ms == 2:
            public = head == "public"
            continue
        if not public:
            continue
        if head == "template":
            ms = _skip_angle(toks, ms + 1)
            if ms >= me:
                continue
            head = toks[ms].text
        if head in ("class", "struct"):
            _class_inventory(src, toks, all_toks, ms, me, entry, f"{full}::")
            continue
        if head == "enum":
            _enum_inventory(toks, ms, me, entry)
            continue
        if head in ("using", "typedef"):
            alias = _alias_name(toks, ms, me)
            if alias:
                entry["exports"].append(alias)
            continue
        if head in ("friend", "static_assert"):
            continue
        fname = _function_name(toks, ms, me)
        if fname:
            cls["methods"].setdefault(
                fname,
                {
                    "signature": _signature(src, toks, ms, me),
                    "doc": _doc_before(all_toks, toks[ms].start),
                    "abstract": "= 0" in src[toks[ms].start : toks[me - 1].end],
                },
            )
            continue
        field = _field_name(toks, ms, me)
        if field and field not in cls["fields"]:
            cls["fields"].append(field)


def header_inventory(src: str, rel: str) -> dict[str, Any]:
    entry: dict[str, Any] = {
        "path": rel,
        "private": False,
        "doc": "",
        "classes": {},
        "functions": {},
        "exports": [],
    }
    try:
        all_toks = [t for t in tokenize(src) if t.kind != "pp"]
    except SyntaxError:
        return entry
    toks = [t for t in all_toks if t.kind != "comment"]
    scope_inventory(src, toks, all_toks, 0, len(toks), entry)
    entry["exports"] = sorted(set(entry["exports"]))
    entry["internal"] = {"classes": {}, "functions": []}
    return entry


# --- language -----------------------------------------------------------------------------


class CppLanguage(Language):
    name = "cpp"
    display = "C++"
    fence = "cpp"
    source_suffixes = (".cpp", ".h", ".hpp", ".cc", ".inl")
    test_template = "test_ctest.sh.j2"
    tests_load_at_base = False

    # --- tests ---------------------------------------------------------------------------

    def requirement_tags(self, source: str) -> dict[str, list[str]]:
        return {c.key: requirement_ids(c.name) for c in test_cases(source)}

    def test_key(self, test_id: str) -> str:
        return test_id.split("::", 1)[-1]

    def static_problems(self, source: str, requirement_ids_: list[str]) -> list[str]:
        try:
            cases = test_cases(source)
        except SyntaxError as exc:
            return [f"syntax error: {exc}"]
        problems: list[str] = []
        if not cases:
            problems.append(f"no tests found (use {FIXTURE_MACRO}(FeatureTest, R1_name) {{...}})")
        for key, count in sorted(Counter(c.key for c in cases).items()):
            if count > 1:
                problems.append(f"duplicate test {key!r}")
        tags = self.requirement_tags(source)
        for key, ids in sorted(tags.items()):
            if not ids:
                problems.append(f"{key!r}: the test name must start with 'R<n>_[R<m>_]'")
            unknown = sorted(set(ids) - set(requirement_ids_))
            if unknown:
                problems.append(f"{key!r}: unknown requirement ids {unknown}")
        covered = {r for ids in tags.values() for r in ids}
        missing = [r for r in requirement_ids_ if r not in covered]
        if missing:
            problems.append(f"requirements with no test: {missing}")
        code = " ".join(t.text for t in code_tokens(source))
        if re.search(r"\bmain \(", code):
            problems.append("no main(): the runner provides it")
        if re.search(r"\bJSONTEST_(FIXTURE|FIXTURE_V2|REGISTER_FIXTURE) \(", code):
            problems.append(f"register tests with {FIXTURE_MACRO} only")
        for quote, path in INCLUDE.findall(source):
            if quote == '"' and path not in ALLOWED_QUOTED_INCLUDES:
                problems.append(f'#include "{path}" is not allowed (use <json/...> headers)')
            if quote == "<" and "/" in path and not path.startswith("json/"):
                problems.append(f"#include <{path}> is not allowed")
        if FORBIDDEN_CALLS.search(source):
            problems.append("no system calls, files, clocks, threads or random numbers")
        return problems

    def syntax_error(self, source: str) -> str | None:
        try:
            toks = code_tokens(source)
        except SyntaxError as exc:
            return f"syntax error: {exc}"
        depth: list[str] = []
        pairs = {")": "(", "]": "[", "}": "{"}
        for tok in toks:
            if tok.kind == "punct" and tok.text in "([{":
                depth.append(tok.text)
            elif tok.kind == "punct" and tok.text in pairs:
                if not depth or depth.pop() != pairs[tok.text]:
                    return f"syntax error: unbalanced {tok.text!r} at line {tok.line}"
        if depth:
            return f"syntax error: unclosed {depth[-1]!r}"
        return None

    def test_sources(self, source: str, keys: set[str]) -> str:
        return "\n\n".join(source[c.start : c.end] for c in test_cases(source) if c.key in keys)

    def unknown_names(
        self, tests: str, known: set[str], instruction: str, package: str
    ) -> list[str]:
        """Qualified names under the package namespace (`Json::X`, `Json::X::Y`) and member
        names (`.name`, `->name`) the tests use that exist neither at base nor in the
        instruction. A name the test file declares itself (a field of a helper struct, a
        local variable) appears bare somewhere in it, not only after `.`, `->` or `::`."""
        toks = code_tokens(tests)
        unknown: set[str] = set()
        local = {
            t.text
            for i, t in enumerate(toks)
            if t.kind == "ident" and not (i and toks[i - 1].text in (".", "->", "::"))
        }

        def member_ok(name: str) -> bool:
            return name in local or ok(name)

        def ok(name: str) -> bool:
            return (
                name in known
                or name in STD_MEMBERS
                or bool(re.search(rf"\b{re.escape(name)}\b", instruction))
            )

        for i, tok in enumerate(toks):
            if tok.text == package and i + 2 < len(toks) and toks[i + 1].text == "::":
                chain = [package]
                j = i + 1
                while j + 1 < len(toks) and toks[j].text == "::" and toks[j + 1].kind == "ident":
                    chain.append(toks[j + 1].text)
                    j += 2
                for part in chain[1:]:
                    if not ok(part):
                        unknown.add("::".join(chain[: chain.index(part) + 1]))
                        break
            elif (
                tok.text in (".", "->")
                and i + 1 < len(toks)
                and toks[i + 1].kind == "ident"
                and not (i and toks[i - 1].kind == "num")
            ):
                name = toks[i + 1].text
                if not member_ok(name):
                    unknown.add(f"{tok.text}{name}")
        return sorted(unknown)

    def base_compile_problems(self, log: str, known: set[str]) -> list[str]:
        """GCC errors of the feature test file that name no identifier missing at base
        (`'X' is not a member of 'Json'`, `'class Json::Value' has no member named 'y'`,
        `'z' was not declared in this scope` all name the missing identifier)."""
        problems: list[str] = []
        errors = [ln for ln in log.splitlines() if ": error: " in ln]
        if not errors:
            return ["no compiler error in the log"]
        cascade: list[str] = []
        new_name = False
        for line in errors:
            message = line.split(": error: ", 1)[1]
            quoted = re.findall("[\u2018'`]([^\u2019'`]+)[\u2019'`]", message)
            names = {
                part
                for q in quoted
                for part in re.findall(r"[A-Za-z_]\w*", q.split("(")[0])
                if part not in KEYWORDS
            }
            if not names and message.startswith("expected "):
                # A parse error that follows an unknown type (`catch (const Json::New& e)`):
                # GCC cannot parse the rest of the declaration. Allowed only after an error
                # about a new name; a real syntax error also fails the oracle run (G3).
                cascade.append(message[:200])
            elif not names or names <= known:
                problems.append(message[:200])
            else:
                new_name = True
        if cascade and not new_name:
            problems += cascade
        return problems

    def collection_error(self, log: str) -> bool:
        return bool(re.search(r"TASKFORGE: (test file failed to compile|no tests were found)", log))

    # --- source --------------------------------------------------------------------------

    def inventory(self, tree_root: Path, profile: Profile) -> dict[str, Any]:
        modules: dict[str, Any] = {}
        extends: dict[str, list[str]] = {}
        for package_dir in profile.package_dirs:
            for path in sorted((tree_root / package_dir).rglob("*.h")):
                rel = path.relative_to(tree_root).as_posix()
                entry = header_inventory(path.read_text(encoding="utf-8"), rel)
                for cname, cls in entry["classes"].items():
                    extends[cname.split("::")[-1]] = cls["bases"]
                modules[rel] = entry
        subclasses: dict[str, list[str]] = {}
        for cname, bases in extends.items():
            for b in bases:
                if b in extends and b != cname:
                    subclasses.setdefault(b, []).append(cname)
        base_classes = {
            k: sorted(v) for k, v in sorted(subclasses.items(), key=lambda kv: (-len(kv[1]), kv[0]))
        }
        virtual = sorted(
            {
                f"{c}.{m}"
                for entry in modules.values()
                for c, cls in entry["classes"].items()
                for m, meth in cls["methods"].items()
                if meth.get("abstract")
            }
        )
        return {
            "modules": modules,
            "extension_points": {
                "base_classes": base_classes,
                "overridable_methods": virtual,
                "decorator_factories": [],
            },
        }

    def public_names(self, inventory: dict[str, Any], package: str) -> set[str]:
        names: set[str] = {package}
        for entry in inventory["modules"].values():
            names.update(entry["exports"])
            names.update(entry["functions"])
            for cname, cls in entry["classes"].items():
                names.update(cname.split("::"))
                names.update(cls["methods"])
                names.update(cls.get("fields", []))
        return names

    def test_map(self, ctx: RunContext, tree_root: Path, cmap: dict[str, Any]) -> dict[str, Any]:
        """Static test map: a test file relates to the headers whose names it uses, and every
        library source file to the test files of the headers it implements (same stem)."""
        from taskforge.capability_map import build_test_map

        defined: dict[str, set[str]] = {}
        for entry in cmap["modules"].values():
            names = set(entry["functions"]) | {c.split("::")[-1] for c in entry["classes"]}
            for cls in entry["classes"].values():
                names |= set(cls["methods"])
            for name in names:
                if len(name) > 2:
                    defined.setdefault(name, set()).add(entry["path"])
        cov: dict[str, dict[str, int]] = {}
        for suite in ctx.profile.test.suite_paths:
            path = tree_root / suite
            files = [path] if path.is_file() else sorted(path.rglob("*.cpp"))
            for file in files:
                rel = file.relative_to(tree_root).as_posix()
                try:
                    toks = code_tokens(file.read_text(encoding="utf-8"))
                except SyntaxError:
                    continue
                for tok in toks:
                    if tok.kind == "ident" and tok.text not in KEYWORDS:
                        for src in defined.get(tok.text, set()):
                            cov.setdefault(src, {})
                            cov[src][rel] = cov[src].get(rel, 0) + 1
        for glob in ctx.profile.source_globs:
            for file in sorted(tree_root.glob(glob)):
                rel = file.relative_to(tree_root).as_posix()
                if rel in cov or not file.is_file():
                    continue
                tests: dict[str, int] = {}
                for header, counts in cov.items():
                    if file.stem.removeprefix("json_") in Path(header).stem:
                        for t, n in counts.items():
                            tests[t] = tests.get(t, 0) + n
                if tests:
                    cov[rel] = tests
        return build_test_map(cov)

    def generate_mutants(
        self, ctx: RunContext, path: str, source: str, lines: set[int], operators: list[str]
    ) -> list[Mutant]:
        return self.mutants_with(ctx, path, source, lines, operators, {})

    def mutants_with(
        self,
        ctx: RunContext,
        path: str,
        source: str,
        lines: set[int],
        operators: list[str],
        patched: dict[str, str],
    ) -> list[Mutant]:
        from taskforge.mutation import Mutant

        try:
            toks = code_tokens(source)
        except SyntaxError:
            return []
        toks = [t for t in toks if t.kind != "chr"]
        found: dict[str, Mutant] = {}
        for line, operator, desc, start, end, text in token_mutations(
            source, lines, operators, toks=toks, null_return="return {};"
        ):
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
        suffix = Path(path).suffix or ".cpp"
        errors = self.compile_errors(
            ctx,
            {f"{m.id}{suffix}": m.source for m in mutants},
            f"mutants:{path}",
            origin=path,
            patched=patched,
        )
        return [m for m in mutants if errors.get(f"{m.id}{suffix}") is None]

    def compile_errors_with(
        self, ctx: RunContext, files: dict[str, str], label: str, patched: dict[str, str]
    ) -> dict[str, str | None]:
        return self.compile_errors(ctx, files, label, patched=patched)

    def compile_errors(
        self,
        ctx: RunContext,
        files: dict[str, str],
        label: str,
        origin: str | None = None,
        patched: dict[str, str] | None = None,
    ) -> dict[str, str | None]:
        """A syntax-and-type check (`-fsyntax-only`) with the repository's include paths,
        inside the task image.

        Without `origin`, `files` maps repository paths to new contents (a decoy's edited
        files): all are put in place together, each is checked, and the tree is restored.
        With `origin`, every file is an alternative version of that one repository file (a
        mutant), checked in its place one at a time. `patched` (the reference patch's
        version of every changed file) is put in place first, so an edit to a source file
        sees the patch's new declarations in the headers."""
        from taskforge.execution import ExecRequest

        workdir = ctx.profile.environment.workdir
        names = sorted(files)
        inputs = {f"f{i}": files[name] for i, name in enumerate(names)}
        flags = _compile_flags(ctx.profile)

        def check(i: int, path: str) -> list[str]:
            lang = "c++-header" if path.endswith((".h", ".hpp", ".inl")) else "c++"
            return [
                f"c++ {flags} -fsyntax-only -x {lang} '{path}' > /tmp/err{i}.txt 2>&1; rc=$?",
                f'printf "%s\\t%s\\t%s\\n" {i} "$rc" '
                f'"$(grep -m1 "error" /tmp/err{i}.txt | head -c 300 | tr "\\t" " ")" '
                ">> /tf/out/status.txt",
            ]

        lines = ["set -u", f"cd {workdir}", ": > /tf/out/status.txt", "mkdir -p /tmp/tforig"]
        targets = [origin] if origin else names
        extra = sorted(p for p in (patched or {}) if p not in targets)
        for j, p in enumerate(extra):
            inputs[f"p{j}"] = (patched or {})[p]
        targets = targets + extra
        for k, path in enumerate(targets):
            lines.append(f"mkdir -p \"$(dirname '{path}')\"")
            lines.append(f"[ -f '{path}' ] && cp -p '{path}' /tmp/tforig/{k}")
        lines += [f"cp /tf/in/p{j} '{p}'" for j, p in enumerate(extra)]
        if origin:
            for i in range(len(names)):
                lines.append(f"cp /tf/in/f{i} '{origin}'")
                lines += check(i, origin)
        else:
            lines += [f"cp /tf/in/f{i} '{path}'" for i, path in enumerate(names)]
            for i, path in enumerate(names):
                lines += check(i, path)
        for k, path in enumerate(targets):
            lines.append(
                f"if [ -f /tmp/tforig/{k} ]; then cp -p /tmp/tforig/{k} '{path}'; "
                f"else rm -f '{path}'; fi"
            )
        result = ctx.executor.run(
            ExecRequest(
                image=ctx.env_image,
                script="\n".join(lines) + "\n",
                files=inputs,
                collect=("status.txt",),
                label=f"syntax:{label}",
                timeout_sec=900,
            )
        )
        out: dict[str, str | None] = {name: "compile check did not run" for name in names}
        for row in result.outputs.get("status.txt", "").splitlines():
            parts = row.split("\t")
            if len(parts) >= 2 and parts[0].isdigit() and int(parts[0]) < len(names):
                name = names[int(parts[0])]
                out[name] = None if parts[1] == "0" else (parts[2] if len(parts) > 2 else "error")
        return out

    def lint_findings(self, ctx: RunContext, root: Path, paths: list[str], label: str) -> list[str]:
        """The repository's own GCC warning flags (`-Wall -Wconversion -Wshadow -Wextra`, as
        its CMakeLists.txt sets them) on the changed files, as they are in the tree at `root`.
        Findings are `path: [-Wflag] message`, without line numbers, so unchanged findings
        that only moved are not counted as new."""
        from taskforge.execution import ExecRequest

        workdir = ctx.profile.environment.workdir
        files = {f"f{i}": (root / p).read_text(encoding="utf-8") for i, p in enumerate(paths)}
        flags = _compile_flags(ctx.profile) + " " + " ".join(LINT_FLAGS)
        lines = ["set -u", f"cd {workdir}", ": > /tf/out/lint.txt"]
        lines += [f"cp /tf/in/f{i} '{p}'" for i, p in enumerate(paths)]
        for p in paths:
            lang = "c++-header" if p.endswith((".h", ".hpp")) else "c++"
            lines.append(
                f"c++ {flags} -fsyntax-only -x {lang} '{p}' >> /tf/out/lint.txt 2>&1 "
                "|| echo 'TASKFORGE: compile failed' >> /tf/out/lint.txt"
            )
        result = ctx.executor.run(
            ExecRequest(
                image=ctx.env_image,
                script="\n".join(lines) + "\n",
                files=files,
                collect=("lint.txt",),
                label=f"lint:{label}",
                timeout_sec=600,
            )
        )
        text = result.outputs.get("lint.txt", "")
        if "TASKFORGE: compile failed" in text and "warning:" not in text:
            raise LintUnavailable(text[-300:])
        out = []
        for line in text.splitlines():
            m = re.match(r"^(.+?):\d+:\d+: warning: (.*?) \[(-W[\w=-]+)\]$", line)
            if m and m.group(1).lstrip("./") in paths:
                out.append(f"{m.group(1).lstrip('./')}: [{m.group(3)}] {m.group(2)}")
        return out

    # --- verifier, agents and prompts ----------------------------------------------------

    def cheat_script(self) -> str:
        return CHEAT_SCRIPT

    def prompt_vars(self) -> dict[str, str]:
        return {
            "language": self.display,
            "fence": self.fence,
            "snippets": "C++ snippets (a whole program with main(), linked against the library)",
            "linter": "GCC warnings",
        }

    def test_rules(self, adapter: str, package: str) -> str:
        return TEST_RULES.format(adapter=adapter)


LINT_FLAGS = ("-Wall", "-Wconversion", "-Wshadow", "-Wextra")


def _compile_flags(profile: Profile) -> str:
    """Language standard and include paths: the library's public headers and every source
    directory (so a source file's own private headers resolve)."""
    dirs = sorted({str(Path(g).parent).split("*")[0].rstrip("/") for g in profile.source_globs})
    incs = " ".join(f"-I{d}" for d in ["include", *dirs, *profile.package_dirs] if d)
    return f"-std=c++11 {incs}"
