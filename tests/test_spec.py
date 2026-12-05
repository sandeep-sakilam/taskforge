import pytest
from pydantic import ValidationError

from taskforge.spec import FeatureSpec, render_instruction


def make_spec(**kw: object) -> FeatureSpec:
    data: dict[str, object] = {
        "id": "demo",
        "title": "Add `shout` helper",
        "family": "text",
        "change_kind": "new-helper",
        "summary": "Adds a helper that upper-cases text.",
        "motivation": "Users want loud text.",
        "public_api": [
            {
                "name": "shout",
                "kind": "function",
                "signature": "shout(text: str, marks: int = 1) -> str",
                "importable_from": "minirepo",
                "description": "Upper-cases text and appends exclamation marks.",
            }
        ],
        "requirements": [
            {"id": "R1", "text": 'shout("hi") returns "HI!".'},
            {"id": "R2", "text": 'shout("hi", marks=3) returns "HI!!!".'},
            {"id": "R3", "text": 'shout("hi", marks=-1) raises ValueError("marks must be >= 0").'},
        ],
        "examples": [
            {
                "description": "Basic use:",
                "language": "python",
                "code": 'print(shout("hey"))',
                "expected_output": "HEY!",
            }
        ],
        "edge_cases": ['shout("") returns "!".'],
        "out_of_scope": ["No changes to slugify."],
        "compatibility": ["Existing helpers are unchanged."],
    }
    data.update(kw)
    return FeatureSpec.model_validate(data)


def test_render_instruction_sections() -> None:
    text = render_instruction(make_spec())
    assert text.startswith("# Add `shout` helper\n")
    for heading in (
        "## Motivation",
        "## Required behaviour",
        "## Public API",
        "## Examples",
        "## Edge cases",
        "## Out of scope",
        "## Compatibility",
    ):
        assert heading in text
    assert '1. **R1.** shout("hi") returns "HI!".' in text
    assert "Importable from `minirepo`." in text
    assert "Expected output:" in text and "HEY!" in text
    assert "existing test suite must keep passing" in text
    assert "\n\n\n" not in text


def test_render_is_deterministic() -> None:
    assert render_instruction(make_spec()) == render_instruction(make_spec())


def test_requirements_must_be_numbered() -> None:
    with pytest.raises(ValidationError):
        make_spec(requirements=[{"id": "R2", "text": "x"}] * 3)
    with pytest.raises(ValidationError):
        make_spec(requirements=[{"id": "R1", "text": "x"}])
