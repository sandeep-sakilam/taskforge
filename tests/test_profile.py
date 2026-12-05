import json
from pathlib import Path

import pytest
import yaml

from taskforge.environment import render_dockerfile
from taskforge.profile import ProfileError, load_profile, profile_json_schema

ROOT = Path(__file__).resolve().parent.parent


def test_committed_schema_matches_model() -> None:
    committed = json.loads((ROOT / "profiles" / "schema.json").read_text())
    assert committed == json.loads(json.dumps(profile_json_schema()))


def test_click_profile_loads() -> None:
    profile = load_profile(ROOT / "profiles" / "click.yaml")
    assert profile.base_commit == "cf19179e8e2fd54c601378cec9e0d21bb12b6fb1"
    assert profile.license == "BSD-3-Clause"
    assert len(profile.feature_families) == 10
    assert len(profile.change_kinds) == 5
    assert profile.tasks_dirname == "click-8.5.1"


@pytest.mark.parametrize(
    ("path", "kind"),
    [
        ("src/click/core.py", "source"),
        ("src/click/types.py", "source"),
        ("tests/test_basic.py", "forbidden"),
        ("pyproject.toml", "forbidden"),
        ("docs/api.md", "docs"),
        ("CHANGES.md", "changelog"),
        ("examples/x.py", "other"),
    ],
)
def test_classify_path(path: str, kind: str) -> None:
    profile = load_profile(ROOT / "profiles" / "click.yaml")
    assert profile.classify_path(path) == kind


def test_invalid_profile_is_rejected_with_location(tmp_path: Path) -> None:
    data = yaml.safe_load((ROOT / "profiles" / "click.yaml").read_text())
    data["base_commit"] = "abc"
    bad = tmp_path / "bad.yaml"
    bad.write_text(yaml.safe_dump(data))
    with pytest.raises(ProfileError, match="base_commit"):
        load_profile(bad)


def test_unknown_field_rejected(tmp_path: Path) -> None:
    data = yaml.safe_load((ROOT / "profiles" / "click.yaml").read_text())
    data["surprise"] = 1
    bad = tmp_path / "bad.yaml"
    bad.write_text(yaml.safe_dump(data))
    with pytest.raises(ProfileError):
        load_profile(bad)


def test_dockerfile_pins_commit_and_digest() -> None:
    profile = load_profile(ROOT / "profiles" / "click.yaml")
    text = render_dockerfile(profile)
    assert f"git fetch -q --depth 1 origin {profile.base_commit}" in text
    assert f'test "$(git rev-parse HEAD)" = "{profile.base_commit}"' in text
    assert profile.environment.base_image_digest in text
    assert "solution" not in text.split("Nothing from solution/")[1]
    assert "repo.bundle" not in text
