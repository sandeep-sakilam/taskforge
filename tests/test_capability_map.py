from pathlib import Path

from taskforge.capability_map import (
    build_test_map,
    inventory,
    module_name,
    public_names,
    render_excerpt,
)

MINI = Path(__file__).resolve().parent / "fixtures" / "minirepo"


def test_module_name() -> None:
    assert module_name("src/click/core.py", "src/click") == "click.core"
    assert module_name("src/click/__init__.py", "src/click") == "click"
    assert module_name("pkg/a/b.py", "pkg") == "pkg.a.b"


def test_inventory_on_fixture() -> None:
    inv = inventory(MINI, ["src/minirepo"])
    mods = inv["modules"]
    assert set(mods) == {"minirepo", "minirepo.text", "minirepo.units"}
    assert mods["minirepo"]["exports"] == ["parse_size", "slugify", "truncate"]
    sig = mods["minirepo.text"]["functions"]["slugify"]["signature"]
    assert sig == "slugify(text: str, sep: str='-') -> str"
    assert mods["minirepo.text"]["functions"]["slugify"]["doc"].startswith("Lowercase")


def test_extension_points(tmp_path: Path) -> None:
    pkg = tmp_path / "src" / "p"
    pkg.mkdir(parents=True)
    (pkg / "__init__.py").write_text("")
    (pkg / "m.py").write_text(
        "class Base:\n"
        "    def convert(self, v):\n"
        "        raise NotImplementedError\n"
        "class A(Base):\n    pass\n"
        "class B(Base):\n    pass\n"
        "def deco(name):\n"
        "    def wrap(f):\n        return f\n"
        "    return wrap\n"
    )
    inv = inventory(tmp_path, ["src/p"])
    ext = inv["extension_points"]
    assert ext["base_classes"] == {"p.m.Base": ["A", "B"]}
    assert ext["overridable_methods"] == ["p.m.Base.convert"]
    assert ext["decorator_factories"] == ["p.m.deco"]
    names = public_names(inv, "p")
    assert {"Base", "p.m.Base", "Base.convert", "deco"} <= names


def test_build_test_map_both_directions() -> None:
    cov = {"src/a.py": {"tests/t1.py": 5, "tests/t2.py": 9}, "src/b.py": {"tests/t1.py": 1}}
    out = build_test_map(cov)
    assert out["source_to_tests"]["src/a.py"] == ["tests/t2.py", "tests/t1.py"]
    assert out["test_to_sources"]["tests/t1.py"] == ["src/a.py", "src/b.py"]


def test_render_excerpt_is_bounded() -> None:
    inv = inventory(MINI, ["src/minirepo"])
    cmap = {
        "repo": "r",
        "base_commit": "0" * 40,
        "public_package": "minirepo",
        **inv,
        "tests": {"source_to_tests": {}, "test_to_sources": {}},
    }
    text = render_excerpt(cmap)
    assert "def slugify(text: str, sep: str='-') -> str" in text
    assert len(render_excerpt(cmap, max_chars=50)) < 120
    only = render_excerpt(cmap, modules=["minirepo.units"])
    assert "parse_size" in only and "slugify" not in only
