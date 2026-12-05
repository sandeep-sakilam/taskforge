"""The TypeScript language layer and the vitest adapter (host-side parts, no Docker)."""

from __future__ import annotations

from pathlib import Path

from taskforge.adapters import get_adapter
from taskforge.languages import language_for
from taskforge.languages.typescript import (
    TypeScriptLanguage,
    module_inventory,
    module_path,
    token_mutations,
    tokenize,
    used_chains,
)
from taskforge.languages.typescript import test_calls as find_test_calls
from taskforge.profile import load_profile

ROOT = Path(__file__).resolve().parents[1]
TS = TypeScriptLanguage()

TESTS = """\
import { expect, test } from "vitest";
import * as z from "zod/v4";

test("R1: strips unknown keys", () => {
  const s = z.object({ a: z.string() }).strict();
  expect(s.parse({ a: "x" })).toEqual({ a: "x" });
});

test("R1, R2: rejects `bad` input", () => {
  expect(() => z.string().shout().parse(1)).toThrow();
});
"""


def test_language_for_zod_profile_is_typescript() -> None:
    profile = load_profile(ROOT / "profiles" / "zod.yaml")
    assert isinstance(language_for(profile), TypeScriptLanguage)
    assert profile.feature_suffix == ".test.ts"


def test_tokenizer_keeps_strings_templates_and_comments_whole() -> None:
    toks = tokenize('const a = `x ${b + "}"} y`; // c\n/* d */ e >>= 1;')
    kinds = {t.text: t.kind for t in toks}
    assert kinds["// c"] == "comment"
    assert kinds["/* d */"] == "comment"
    assert any(t.text.startswith("`x ") and t.text.endswith("y`") for t in toks)
    assert ">>=" in kinds


def test_requirement_tags_and_test_keys() -> None:
    tags = TS.requirement_tags(TESTS)
    assert tags == {
        "R1: strips unknown keys": ["R1"],
        "R1, R2: rejects `bad` input": ["R1", "R2"],
    }
    assert TS.test_key("src/a.test.ts::suite > R1: strips unknown keys") == (
        "R1: strips unknown keys"
    )
    assert [c.title for c in find_test_calls(TESTS)] == list(tags)


def test_static_problems() -> None:
    assert TS.static_problems(TESTS, ["R1", "R2"]) == []
    problems = TS.static_problems(TESTS, ["R1", "R2", "R3"])
    assert any("R3" in p for p in problems)
    bad = TESTS.replace('test("R1: strips', 'test.only("strips')
    problems = TS.static_problems(bad, ["R1", "R2"])
    assert any(".only" in p for p in problems)
    assert any("must start with" in p for p in problems)
    assert any(
        "snapshot" in p
        for p in TS.static_problems(TESTS + "expect(1).toMatchSnapshot();", ["R1", "R2"])
    )


def test_syntax_error_on_unbalanced_brackets() -> None:
    assert TS.syntax_error(TESTS) is None
    assert TS.syntax_error("test('x', () => { foo(;") is not None


def test_test_sources_returns_only_named_tests() -> None:
    out = TS.test_sources(TESTS, {"R1, R2: rejects `bad` input"})
    assert "shout" in out
    assert "strict" not in out


def test_used_chains_and_unknown_names() -> None:
    chains = used_chains(TESTS, "zod")
    assert ["zod", "string", "shout", "parse"] in chains
    known = {"object", "string", "strict", "parse"}
    assert TS.unknown_names(TESTS, known, "Add `shout()`.", "zod") == []
    assert TS.unknown_names(TESTS, known, "nothing named", "zod") == ["zod.string.shout"]


def test_collection_error() -> None:
    assert TS.collection_error("FAIL  a.test.ts [ a.test.ts ]\nError: Transform failed")
    assert not TS.collection_error("Tests  3 passed (3)")


def test_module_path_and_inventory() -> None:
    assert module_path("packages/zod/src/v4/classic/schemas.ts", "zod") == (
        "zod/v4/classic/schemas"
    )
    assert module_path("packages/zod/src/v4/core/index.ts", "zod") == "zod/v4/core"
    src = """\
/** Makes a thing. */
export function make<T extends Map<string, Array<number>>>(x: T): T { return x; }
export interface ZodFoo<T> extends ZodType<T>, Other {
  /** Shouts. */
  shout(): this;
  $internal: number;
}
export class Bar extends Base {
  run(a: number): void {}
}
"""
    inv = module_inventory(src, "packages/zod/src/v4/classic/foo.ts")
    assert "make" in inv["functions"]
    assert inv["functions"]["make"]["doc"] == "Makes a thing."
    assert set(inv["classes"]["ZodFoo"]["bases"]) == {"ZodType", "Other"}
    assert "shout" in inv["classes"]["ZodFoo"]["methods"]
    assert inv["classes"]["Bar"]["bases"] == ["Base"]


def test_token_mutations_only_touch_requested_lines() -> None:
    src = "function f(a: number) {\n  if (a < 3) return a === 1;\n  return a;\n}\n"
    muts = token_mutations(src, {2}, ["compare-flip", "boundary-shift", "return-none"])
    assert muts
    assert all(m[0] == 2 for m in muts)
    replacements = {m[5] for m in muts}
    assert ">=" in replacements
    assert "<=" in replacements
    assert "!==" in replacements
    # generic angle brackets are not comparisons
    generic = "const m = new Map<string, number>();\n"
    assert not token_mutations(generic, {1}, ["compare-flip", "boundary-shift"])


def test_vitest_adapter_command_and_config() -> None:
    profile = load_profile(ROOT / "profiles" / "zod.yaml")
    adapter = get_adapter(profile)
    assert adapter.scheme == "vitest"
    config = adapter.config_files()["vitest.config.mjs"]
    assert "import" not in config
    cmd = adapter.run_command("/tmp/cfg", "/logs/junit.xml", ["a b.test.ts"])
    assert "NO_COLOR=1" in cmd
    assert "--config /tmp/cfg/vitest.config.mjs" in cmd
    assert "--outputFile.junit=/logs/junit.xml" in cmd
    assert "'a b.test.ts'" in cmd


def test_upstream_overlay_dockerfile_takes_only_source_files_from_upstream() -> None:
    from taskforge.adversarial import _last_error_line, upstream_overlay_dockerfile
    from taskforge.environment import render_dockerfile

    profile = load_profile(ROOT / "profiles" / "zod.yaml")
    base = render_dockerfile(profile)
    overlay = upstream_overlay_dockerfile(profile, "f" * 40)
    assert profile.base_commit in overlay
    assert f"git checkout -q {'f' * 40} -- ':(glob)packages/zod/src/v4/**/*.ts'" in overlay
    assert overlay != base
    err = (
        "#10 2.4 Unsupported package manager specification (nub@0.8.3)\n"
        "ERROR: failed to build: failed to solve: exit code: 1"
    )
    assert _last_error_line(err) == "#10 2.4 Unsupported package manager specification (nub@0.8.3)"


def test_exported_names_cover_re_exports_outside_the_package_dirs(tmp_path: Path) -> None:
    from taskforge.languages.typescript import exported_names

    src = tmp_path / "pkg" / "src" / "v4"
    (src / "classic").mkdir(parents=True)
    (src / "locales").mkdir()
    (src / "classic" / "external.ts").write_text(
        'export * as locales from "../locales/index.js";\nexport function number() {}\n'
    )
    (src / "locales" / "index.ts").write_text(
        'export { default as fr } from "./fr.js";\nexport type { Thing, Other as Alias };\n'
    )
    (src / "classic" / "tests").mkdir()
    (src / "classic" / "tests" / "a.test.ts").write_text("export const hidden = 1;\n")
    names = exported_names(tmp_path, ["pkg/src/v4/classic"])
    assert {"locales", "number", "fr", "Thing", "Alias"} <= names
    assert "hidden" not in names
    assert "default" not in names
