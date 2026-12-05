from pathlib import Path

from taskforge.implementer import check_patch, patch_paths, source_line_count, write_guard
from taskforge.profile import load_profile

PROFILE = load_profile(Path(__file__).resolve().parent.parent / "profiles" / "click.yaml")


def diff(path: str, new_file: bool = False) -> str:
    src = "/dev/null" if new_file else f"a/{path}"
    hunk = "@@ -0,0 +1,2 @@\n" if new_file else "@@ -1,1 +1,2 @@\n x = 1\n"
    body = "+y = 2\n+z = 3\n" if new_file else "+y = 2\n"
    return f"diff --git a/{path} b/{path}\n--- {src}\n+++ b/{path}\n{hunk}{body}"


def test_patch_paths_and_lines() -> None:
    patch = diff("src/click/core.py") + diff("CHANGES.md")
    assert patch_paths(patch) == ["CHANGES.md", "src/click/core.py"]
    assert source_line_count(PROFILE, patch) == 1


def test_check_patch_accepts_source_docs_changelog() -> None:
    patch = diff("src/click/core.py") + diff("docs/api.md") + diff("CHANGES.md")
    assert check_patch(PROFILE, patch) == []


def test_check_patch_rejects_tests_and_config() -> None:
    assert any("off limits" in p for p in check_patch(PROFILE, diff("tests/test_basic.py")))
    assert any("off limits" in p for p in check_patch(PROFILE, diff("pyproject.toml")))
    assert any(
        "not a source" in p for p in check_patch(PROFILE, diff("examples/new.py", new_file=True))
    )
    assert check_patch(PROFILE, "") == ["the patch is empty"]
    assert "the patch changes no source file" in check_patch(PROFILE, diff("CHANGES.md"))


def test_write_guard() -> None:
    guard = write_guard(PROFILE)
    assert guard("src/click/types.py") is None
    assert guard("tests/conftest.py") is not None
    assert guard("uv.lock") is not None
    assert guard(".github/workflows/x.yml") is not None
