"""Write the idea-deck text (docs/IDEA_DECK.md) into a copy of the organisers' template.

Usage:
    python scripts/fill_idea_deck.py [--template PATH] [--deck docs/IDEA_DECK.md]
                                     [--out build/IDEA_DECK.pptx]

The template defaults to the first `.pptx` in `docs/organizer/`. Each `## Slide N: Title`
section fills the template slide whose text best matches its title (the title placeholder gets
the title; the body placeholder, or the largest text box, gets the bullets). Sections with no
matching slide are appended with the template's title-and-content layout. A `[image: path]`
bullet places that picture in the body area, and the slide's other bullets go to its speaker
notes. Without a template, a plain 16:9 deck is written so the text can still be checked.
The template itself is never modified.
"""

from __future__ import annotations

import argparse
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from pptx import Presentation
from pptx.util import Emu, Inches, Pt

ROOT = Path(__file__).resolve().parents[1]
HEADING = re.compile(r"^## Slide \d+:\s*(.+?)\s*$")
IMAGE = re.compile(r"^\[image:\s*(.+?)\s*\]$")
STOP = {"the", "a", "an", "and", "of", "its", "how", "it", "to", "for", "your", "our"}


@dataclass
class Slide:
    title: str
    bullets: list[tuple[int, str]] = field(default_factory=list)
    images: list[str] = field(default_factory=list)


def plain(text: str) -> str:
    """Markdown emphasis and code marks removed."""
    return re.sub(r"\*\*(.+?)\*\*|`([^`]*)`", lambda m: m.group(1) or m.group(2) or "", text)


def parse_deck(text: str) -> list[Slide]:
    slides: list[Slide] = []
    for raw in text.splitlines():
        m = HEADING.match(raw)
        if m:
            slides.append(Slide(plain(m.group(1))))
            continue
        if not slides or not raw.strip():
            continue
        stripped = raw.lstrip()
        indent = len(raw) - len(stripped)
        if stripped.startswith("- "):
            body = stripped[2:].strip()
            image = IMAGE.match(body)
            if image:
                slides[-1].images.append(image.group(1))
            else:
                slides[-1].bullets.append((indent // 2, plain(body)))
        elif slides[-1].bullets:  # continuation of the previous bullet
            level, prev = slides[-1].bullets[-1]
            slides[-1].bullets[-1] = (level, f"{prev} {plain(stripped)}")
    return slides


def words(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z]+", text.lower()) if w not in STOP}


def slide_text(slide: Any) -> str:
    return " ".join(s.text_frame.text for s in slide.shapes if s.has_text_frame)


def title_shape(slide: Any) -> Any:
    try:
        return slide.shapes.title
    except (KeyError, AttributeError):
        return None


def body_shape(slide: Any) -> Any:
    """The body placeholder, else the largest text box that is not the title."""
    title = title_shape(slide)
    candidates = [s for s in slide.shapes if s.has_text_frame and s is not title]
    holders = [s for s in candidates if s.is_placeholder]
    pool = holders or candidates
    if not pool:
        return None
    return max(pool, key=lambda s: (s.width or 0) * (s.height or 0))


def content_layout(prs: Any) -> Any:
    for layout in prs.slide_layouts:
        kinds = {ph.placeholder_format.type for ph in layout.placeholders}
        names = {int(k) for k in kinds}
        if 1 in names and (2 in names or 7 in names):  # TITLE and BODY / OBJECT
            return layout
    return prs.slide_layouts[min(1, len(prs.slide_layouts) - 1)]


def write_bullets(frame: Any, bullets: list[tuple[int, str]], size: int | None) -> None:
    frame.clear()
    frame.word_wrap = True
    for i, (level, text) in enumerate(bullets):
        para = frame.paragraphs[0] if i == 0 else frame.add_paragraph()
        para.text = text
        para.level = min(level, 4)
        if size:
            for run in para.runs:
                run.font.size = Pt(size - 2 * level)


def body_box(prs: Any, slide: Any) -> tuple[int, int, int, int]:
    body = body_shape(slide)
    if body is not None and body.width and body.height:
        return int(body.left), int(body.top), int(body.width), int(body.height)
    w, h = int(prs.slide_width), int(prs.slide_height)
    return int(w * 0.06), int(h * 0.2), int(w * 0.88), int(h * 0.72)


def fill_slide(prs: Any, slide: Any, spec: Slide, base: Path) -> None:
    title = title_shape(slide)
    if title is not None:
        title.text_frame.text = spec.title
    if spec.images:
        left, top, width, height = body_box(prs, slide)
        body = body_shape(slide)
        if body is not None and body.is_placeholder:
            body._element.getparent().remove(body._element)
        elif body is not None:
            body.text_frame.clear()
        for path in spec.images:
            pic = slide.shapes.add_picture(str(base / path), Emu(left), Emu(top))
            scale = min(width / pic.width, height / pic.height)
            pic.width, pic.height = int(pic.width * scale), int(pic.height * scale)
            pic.left = left + (width - pic.width) // 2
            pic.top = top + (height - pic.height) // 2
        if spec.bullets:
            write_bullets(slide.notes_slide.notes_text_frame, spec.bullets, None)
        return
    body = body_shape(slide)
    if body is None:
        left, top, width, height = body_box(prs, slide)
        body = slide.shapes.add_textbox(Emu(left), Emu(top), Emu(width), Emu(height))
    size = 16 if sum(len(t) for _, t in spec.bullets) > 700 else 18
    write_bullets(body.text_frame, spec.bullets, size)


def fill_deck(template: Path | None, deck: list[Slide], out: Path, base: Path) -> dict[str, Any]:
    """Fill `deck` into a copy of `template` (or a plain deck); return what went where."""
    if template is not None:
        prs = Presentation(str(template))
    else:
        prs = Presentation()
        prs.slide_width, prs.slide_height = Inches(13.333), Inches(7.5)
    existing = list(prs.slides)
    used: set[int] = set()
    placed: list[dict[str, Any]] = []
    for spec in deck:
        want = words(spec.title)
        best, score = None, 0
        for i, s in enumerate(existing):
            if i in used:
                continue
            overlap = len(want & words(slide_text(s)))
            if overlap > score:
                best, score = i, overlap
        if best is not None:
            used.add(best)
            target = existing[best]
            where = f"template slide {best + 1}"
        else:
            target = prs.slides.add_slide(content_layout(prs))
            where = "appended"
        fill_slide(prs, target, spec, base)
        placed.append({"slide": spec.title, "where": where})
    out.parent.mkdir(parents=True, exist_ok=True)
    prs.save(str(out))
    return {"template": str(template) if template else None, "out": str(out), "slides": placed}


def find_template(folder: Path) -> Path | None:
    found = sorted(p for p in folder.glob("*.pptx") if not p.name.startswith("~$"))
    return found[0] if found else None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--template", type=Path, default=None)
    parser.add_argument("--deck", type=Path, default=ROOT / "docs" / "IDEA_DECK.md")
    parser.add_argument("--out", type=Path, default=ROOT / "build" / "IDEA_DECK.pptx")
    args = parser.parse_args(argv)
    template = args.template or find_template(ROOT / "docs" / "organizer")
    if template is None:
        print(
            "No organiser template (.pptx) in docs/organizer/: writing a plain draft deck. "
            "Add the template there unchanged and run this again.",
            file=sys.stderr,
        )
    slides = parse_deck(args.deck.read_text(encoding="utf-8"))
    result = fill_deck(template, slides, args.out, args.deck.resolve().parents[1])
    for row in result["slides"]:
        print(f"{row['where']:>18}  {row['slide']}")
    print(f"wrote {result['out']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
