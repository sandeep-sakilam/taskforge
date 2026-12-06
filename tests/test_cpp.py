"""The C++ language layer and the ctest adapter (host-side parts, no Docker)."""

from __future__ import annotations

from pathlib import Path

from taskforge.adapters import get_adapter
from taskforge.languages import language_for
from taskforge.languages.cpp import (
    CppLanguage,
    code_tokens,
    header_inventory,
    requirement_ids,
    tokenize,
)
from taskforge.languages.cpp import (
    test_cases as find_cases,
)
from taskforge.languages.typescript import token_mutations
from taskforge.profile import load_profile

ROOT = Path(__file__).resolve().parents[1]
CPP = CppLanguage()
PROFILE = load_profile(ROOT / "profiles" / "jsoncpp.yaml")

TESTS = """\
#include "jsontest.h"
#include <json/json.h>
#include <string>

struct FeatureTest : JsonTest::TestCase {};

JSONTEST_FIXTURE_LOCAL(FeatureTest, R1_countsKeys) {
  Json::Value v(Json::objectValue);
  v["a"] = 1;
  JSONTEST_ASSERT_EQUAL(1u, v.size());
  JSONTEST_ASSERT_EQUAL(2, v.countDeep());
}

JSONTEST_FIXTURE_LOCAL(FeatureTest, R1_R2_rejectsBad) {
  Json::CharReaderBuilder b;
  b["strictKeys"] = true;
  std::string s = "x";
  JSONTEST_ASSERT(s.size() == 1);
}
"""

HEADER = """\
namespace Json {
/** \\brief Represents a value.
 */
class JSON_API Value {
  friend class ValueIteratorBase;

public:
  using Members = std::vector<String>;
  enum ValueType { nullValue = 0, intValue, objectValue };
  /// Number of members.
  ArrayIndex size() const;
  JSONCPP_DEPRECATED("Use x") bool oldThing() const;
  Value& operator=(const Value& other);
  ~Value();
  struct Comment {
    String text;
  };
  String note_;

private:
  void secretHelper();
};
class JSON_API Builder : public Value::Factory {
public:
  virtual Value* make() const = 0;
};
bool JSON_API parseFromStream(int a, Value* root);
}
"""


def test_language_for_jsoncpp_profile_is_cpp() -> None:
    assert isinstance(language_for(PROFILE), CppLanguage)
    assert PROFILE.feature_suffix == ".cpp"
    assert get_adapter(PROFILE).scheme == "vitest"


def test_tokenizer_handles_strings_chars_raw_strings_and_preprocessor() -> None:
    src = '#include <a.h>\nauto s = R"x(a)" b)x"; char c = \'"\'; // c\nint d = a >> 2;\n'
    toks = tokenize(src)
    kinds = [(t.kind, t.text) for t in toks]
    assert ("pp", "#include <a.h>") in kinds
    assert ("str", 'R"x(a)" b)x"') in kinds
    assert ("chr", "'\"'") in kinds
    assert ("comment", "// c") in kinds
    assert ">>" in [t.text for t in code_tokens(src)]


def test_test_cases_requirement_tags_and_keys() -> None:
    cases = find_cases(TESTS)
    assert [c.key for c in cases] == ["FeatureTest/R1_countsKeys", "FeatureTest/R1_R2_rejectsBad"]
    assert CPP.requirement_tags(TESTS) == {
        "FeatureTest/R1_countsKeys": ["R1"],
        "FeatureTest/R1_R2_rejectsBad": ["R1", "R2"],
    }
    assert requirement_ids("countsKeys") == []
    assert (
        CPP.test_key("src/test_lib_json/taskforge_feature.cpp::FeatureTest/R1_countsKeys")
        == "FeatureTest/R1_countsKeys"
    )
    assert "countDeep" in CPP.test_sources(TESTS, {"FeatureTest/R1_countsKeys"})
    assert "strictKeys" not in CPP.test_sources(TESTS, {"FeatureTest/R1_countsKeys"})


def test_static_problems() -> None:
    assert CPP.static_problems(TESTS, ["R1", "R2"]) == []
    assert any("R3" in p for p in CPP.static_problems(TESTS, ["R1", "R2", "R3"]))
    bad = TESTS.replace("R1_countsKeys", "countsKeys") + "int main() { return 0; }\n"
    bad = bad.replace("#include <string>", '#include "../lib_json/json_tool.h"')
    problems = CPP.static_problems(bad, ["R1", "R2"])
    assert any("must start with" in p for p in problems)
    assert any("main()" in p for p in problems)
    assert any("json_tool.h" in p for p in problems)
    assert any(
        "system calls" in p for p in CPP.static_problems(TESTS + "int x = rand();\n", ["R1", "R2"])
    )


def test_syntax_error_and_collection_error() -> None:
    assert CPP.syntax_error(TESTS) is None
    assert CPP.syntax_error("void f() { g(;") is not None
    assert CPP.collection_error("TASKFORGE: test file failed to compile: x.cpp")
    assert not CPP.collection_error("100% tests passed")


def test_header_inventory() -> None:
    entry = header_inventory(HEADER, "include/json/value.h")
    value = entry["classes"]["Value"]
    assert value["doc"] == "Represents a value."
    assert set(value["methods"]) == {"size", "oldThing"}
    assert value["methods"]["size"]["doc"] == "Number of members."
    assert "note_" in value["fields"]
    assert "Value::Comment" in entry["classes"]
    assert entry["classes"]["Builder"]["bases"] == ["Factory"]
    assert entry["classes"]["Builder"]["methods"]["make"]["abstract"] is True
    assert "parseFromStream" in entry["functions"]
    assert {"Members", "ValueType", "nullValue", "objectValue", "Value"} <= set(entry["exports"])
    names = CPP.public_names({"modules": {"v": entry}}, "Json")
    assert {"Json", "Value", "size", "Comment", "text", "parseFromStream"} <= names
    assert "secretHelper" not in names


def test_unknown_names() -> None:
    known = {"Value", "objectValue", "size", "CharReaderBuilder"}
    assert CPP.unknown_names(TESTS, known, "Adds `Value::countDeep()`.", "Json") == []
    assert CPP.unknown_names(TESTS, known, "nothing", "Json") == [".countDeep"]
    assert CPP.unknown_names("Json::Fancy x;", known, "", "Json") == ["Json::Fancy"]
    helper = "struct Spy { bool seen = false; };\nvoid f(Spy& s) { s.seen = true; s.other(); }"
    assert CPP.unknown_names(helper, known, "", "Json") == [".other"]


def test_cpp_mutations_return_a_default_and_skip_char_literals() -> None:
    src = "bool f(int a) {\n  if (a < 3) return a == 1;\n  char c = 'x';\n  return true;\n}\n"
    toks = [t for t in code_tokens(src) if t.kind != "chr"]
    muts = token_mutations(
        src,
        {2, 3, 4},
        ["compare-flip", "constant-change", "return-none"],
        toks=toks,
        null_return="return {};",
    )
    replacements = {m[5] for m in muts}
    assert {">=", "!=", "return {};", "false", "4"} <= replacements
    assert not any("XX" in r for r in replacements)


def test_ctest_runner_and_verifier_render_from_the_profile() -> None:
    from taskforge.testwriter import render_test_sh

    adapter = get_adapter(PROFILE)
    files = adapter.config_files()
    runner = files["taskforge_ctest.sh"]
    assert "src/test_lib_json/main.cpp) bin=$PWD/build/bin/jsoncpp_test ;;" in runner
    assert '-include "$CFG"/taskforge_feature.h "$file"' in runner
    assert "TASKFORGE: build failed" in runner
    assert "JSONTEST_FIXTURE_V2" in files["taskforge_feature.h"]
    cmd = adapter.run_command("/tmp/cfg", "/logs/junit.xml", ["a b.cpp"])
    assert cmd == "bash /tmp/cfg/taskforge_ctest.sh /tmp/cfg /logs/junit.xml 'a b.cpp'"
    sh = render_test_sh(PROFILE)
    assert "rm -rf build && cmake -S . -B build" in sh
    assert "cp /tests/test_feature.cpp src/test_lib_json/taskforge_feature.cpp" in sh
    assert "--scheme vitest" in sh
    assert "src/test_lib_json/main.cpp src/test_lib_json/taskforge_feature.cpp" in sh


def test_rewritten_ctest_junit_is_read_by_the_grader(tmp_path: Path) -> None:
    from taskforge.grading import parse_junit

    junit = tmp_path / "j.xml"
    junit.write_text(
        '<?xml version="1.0"?><testsuite>'
        '<testcase name="ValueTest/size" classname="src/test_lib_json/main.cpp" status="run"/>'
        '<testcase name="FeatureTest/R1_x" classname="src/f.cpp" status="fail">'
        '<failure message=""/></testcase></testsuite>'
    )
    assert parse_junit(str(junit), "vitest") == {
        "src/test_lib_json/main.cpp::ValueTest/size": "passed",
        "src/f.cpp::FeatureTest/R1_x": "failed",
    }


def test_run_targets_add_the_feature_file_only_when_no_suite_path_holds_it() -> None:
    assert PROFILE.run_targets == [
        "src/test_lib_json/main.cpp",
        "src/test_lib_json/taskforge_feature.cpp",
    ]
    for name in ("click", "zod"):
        other = load_profile(ROOT / "profiles" / f"{name}.yaml")
        assert other.run_targets == list(other.test.suite_paths)


def test_reconcile_shows_the_whole_test_file_when_it_did_not_load() -> None:
    from taskforge.reconcile import failing_source

    whole = failing_source(TESTS, ["src/x.cpp::<collection>"], CPP)
    assert whole == TESTS
    one = failing_source(TESTS, ["src/x.cpp::FeatureTest/R1_countsKeys"], CPP)
    assert "countDeep" in one
    assert "strictKeys" not in one


def test_base_compile_problems_accept_only_errors_about_new_names() -> None:
    known = {"Json", "Value", "asString", "size"}
    log = (
        "src/t.cpp:9:5: error: 'class Json::Value' has no member named 'applyMergePatch'\n"
        "src/t.cpp:12:9: error: 'MergeMode' is not a member of 'Json'\n"
    )
    assert CPP.base_compile_problems(log, known) == []
    wrong = "src/t.cpp:3:1: error: 'class Json::Value' has no member named 'asString'\n"
    assert CPP.base_compile_problems(wrong, known) != []
    assert CPP.base_compile_problems("all good", known) == ["no compiler error in the log"]
    syntax = "src/t.cpp:4:2: error: expected ';' before '}' token\n"
    assert CPP.base_compile_problems(syntax, known) != []
    cascade = (
        "src/t.cpp:6:18: error: 'ParseError' in namespace 'Json' does not name a type\n"
        "src/t.cpp:6:32: error: expected ')' before 'const'\n"
        "src/t.cpp:6:33: error: expected '{' before 'const'\n"
    )
    assert CPP.base_compile_problems(cascade, known) == []


def test_fail_to_pass_comes_from_the_test_file_when_it_cannot_compile_at_base(
    tmp_path: Path,
) -> None:
    from taskforge.hashing import write_json
    from taskforge.package import assemble_inputs

    run = tmp_path / "run"
    folder = run / "tasks" / "t1"
    folder.mkdir(parents=True)
    from tests.test_spec import make_spec

    write_json(folder / "spec.json", make_spec(id="t1").model_dump())
    (folder / "solution.attempt1.patch").write_text("diff\n")
    (folder / "test_feature.attempt1.cpp").write_text(TESTS)
    write_json(folder / "testwriter.attempt1.json", {"base_runs": [{}]})
    write_json(run / "intake" / "baseline.json", {"regression": ["src/m.cpp::A/b"]})
    inputs = assemble_inputs(run, PROFILE, "t1")
    assert inputs.fail_to_pass == [
        "src/test_lib_json/taskforge_feature.cpp::FeatureTest/R1_R2_rejectsBad",
        "src/test_lib_json/taskforge_feature.cpp::FeatureTest/R1_countsKeys",
    ]
    assert inputs.pass_to_pass == ["src/m.cpp::A/b"]


def test_compile_checks_put_the_reference_patch_in_place() -> None:
    from types import SimpleNamespace

    seen: list[object] = []

    class Exec:
        def run(self, req: object) -> object:
            seen.append(req)
            return SimpleNamespace(outputs={"status.txt": "0\t0\t\n1\t1\terror: x\n"})

    ctx = SimpleNamespace(profile=PROFILE, executor=Exec(), env_image="img")
    patched = {"include/json/value.h": "H", "src/lib_json/json_value.cpp": "C"}
    out = CPP.compile_errors_with(
        ctx,  # type: ignore[arg-type]
        {"src/lib_json/json_value.cpp": "C2"},
        "decoy",
        patched,
    )
    assert out == {"src/lib_json/json_value.cpp": None}
    req = seen[-1]
    script = req.script  # type: ignore[attr-defined]
    assert req.files == {"f0": "C2", "p0": "H"}  # type: ignore[attr-defined]
    assert "cp /tf/in/p0 'include/json/value.h'" in script
    assert script.index("cp /tf/in/p0") < script.index("-fsyntax-only")
    assert "cp -p /tmp/tforig/1 'include/json/value.h'" in script
