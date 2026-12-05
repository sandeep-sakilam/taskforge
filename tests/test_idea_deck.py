"""scripts/fill_idea_deck.py: parsing docs/IDEA_DECK.md and filling a template copy."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from types import ModuleType

import pytest

pptx = pytest.importorskip("pptx")

ROOT = Path(__file__).resolve().parents[1]
DECK = ROOT / "docs" / "IDEA_DECK.md"
SLIDES = [
    "Team name",
    "Problem statement",
    "Idea",
    "How it differs and its USP",
    "Features",
    "Process flow",
    "Wireframe of the report",
    "Architecture",
    "Technologies",
    "Cost",
    "Deliverables",
]


def _script() -> ModuleType:
    spec = importlib.util.spec_from_file_location(
        "fill_idea_deck", ROOT / "scripts" / "fill_idea_deck.py"
    )
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module  # dataclasses look the module up while it loads
    spec.loader.exec_module(module)
    return module


def _all_text(prs: object) -> str:
    return "\n".join(
        s.text_frame.text
        for slide in prs.slides
        for s in slide.shapes
        if s.has_text_frame  # type: ignore[attr-defined]
    )


def test_deck_text_has_every_template_slide() -> None:
    slides = _script().parse_deck(DECK.read_text())
    assert [s.title for s in slides] == SLIDES
    by_title = {s.title: s for s in slides}
    assert by_title["Architecture"].images == ["docs/architecture.png"]
    assert (ROOT / "docs" / "architecture.png").is_file()
    problem = " ".join(t for _, t in by_title["Problem statement"].bullets)
    assert "Fresh, trustworthy coding tasks are the bottleneck" in problem
    assert "**" not in problem and "`" not in problem
    assert all(s.bullets for s in slides)


def test_plain_deck_without_template(tmp_path: Path) -> None:
    mod = _script()
    out = tmp_path / "deck.pptx"
    result = mod.fill_deck(None, mod.parse_deck(DECK.read_text()), out, ROOT)
    prs = pptx.Presentation(str(out))
    assert len(prs.slides) == len(SLIDES)
    assert all(r["where"] == "appended" for r in result["slides"])
    assert "bottleneck in evaluating AI coding systems" in _all_text(prs)


def test_fills_matching_template_slides_and_keeps_the_template(tmp_path: Path) -> None:
    mod = _script()
    template = tmp_path / "template.pptx"
    prs = pptx.Presentation()
    for title, hint in [
        ("Team Name", "Enter your team name"),
        ("Problem Statement", "Describe the problem you solve"),
        ("Architecture Diagram", "Paste the architecture here"),
    ]:
        slide = prs.slides.add_slide(prs.slide_layouts[1])
        slide.shapes.title.text = title
        slide.placeholders[1].text = hint
    prs.save(str(template))
    before = template.read_bytes()

    out = tmp_path / "filled.pptx"
    result = mod.fill_deck(template, mod.parse_deck(DECK.read_text()), out, ROOT)
    assert template.read_bytes() == before
    where = {r["slide"]: r["where"] for r in result["slides"]}
    assert where["Team name"] == "template slide 1"
    assert where["Problem statement"] == "template slide 2"
    assert where["Architecture"] == "template slide 3"
    filled = pptx.Presentation(str(out))
    assert len(filled.slides) == len(SLIDES)
    problem = filled.slides[1]
    text = " ".join(s.text_frame.text for s in problem.shapes if s.has_text_frame)
    assert "Describe the problem" not in text and "bottleneck" in text
    arch = filled.slides[2]
    assert any(s.shape_type == 13 for s in arch.shapes)  # a picture
    assert "Model layer" in arch.notes_slide.notes_text_frame.text
