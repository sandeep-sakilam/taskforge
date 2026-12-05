"""Draw the TaskForge architecture diagram (docs/architecture.png) with Pillow.

Usage: python scripts/draw_architecture.py [OUT]
"""

from __future__ import annotations

import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

W, H = 1920, 1080
INK = (31, 41, 55)
MUTED = (100, 116, 139)
LINE = (71, 85, 105)
FILL = {
    "stage": (226, 232, 240),
    "task": (219, 234, 254),
    "blind": (254, 243, 199),
    "gate": (220, 252, 231),
    "layer": (243, 244, 246),
    "out": (237, 233, 254),
}
FONT_PATHS = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/Library/Fonts/Arial.ttf",
    "C:/Windows/Fonts/arial.ttf",
]


def font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    for path in FONT_PATHS:
        p = path.replace("DejaVuSans.ttf", "DejaVuSans-Bold.ttf") if bold else path
        if Path(p).is_file():
            return ImageFont.truetype(p, size)
    return ImageFont.load_default(size=size)


def box(
    d: ImageDraw.ImageDraw,
    xy: tuple[int, int, int, int],
    title: str,
    lines: list[str],
    kind: str,
) -> tuple[int, int, int, int]:
    d.rounded_rectangle(xy, radius=16, fill=FILL[kind], outline=LINE, width=2)
    x0, y0, x1, _ = xy
    cx = (x0 + x1) // 2
    d.text((cx, y0 + 14), title, font=font(24, bold=True), fill=INK, anchor="mt")
    for i, line in enumerate(lines):
        d.text((cx, y0 + 50 + i * 26), line, font=font(18), fill=MUTED, anchor="mt")
    return xy


def arrow(d: ImageDraw.ImageDraw, a: tuple[int, int], b: tuple[int, int]) -> None:
    d.line([a, b], fill=LINE, width=3)
    (x0, y0), (x1, y1) = a, b
    if abs(x1 - x0) >= abs(y1 - y0):
        s = 1 if x1 > x0 else -1
        d.polygon([(x1, y1), (x1 - 14 * s, y1 - 8), (x1 - 14 * s, y1 + 8)], fill=LINE)
    else:
        s = 1 if y1 > y0 else -1
        d.polygon([(x1, y1), (x1 - 8, y1 - 14 * s), (x1 + 8, y1 - 14 * s)], fill=LINE)


def right(b: tuple[int, int, int, int]) -> tuple[int, int]:
    return b[2], (b[1] + b[3]) // 2


def left(b: tuple[int, int, int, int]) -> tuple[int, int]:
    return b[0], (b[1] + b[3]) // 2


def draw(out: Path) -> None:
    img = Image.new("RGB", (W, H), "white")
    d = ImageDraw.Draw(img)
    d.text((60, 36), "TaskForge architecture", font=font(40, bold=True), fill=INK)
    d.text(
        (60, 90),
        "repository profile in, verified Harbor 0.25 tasks out; the model writes, Docker grades",
        font=font(22),
        fill=MUTED,
    )

    # Row 1: run-level stages.
    y0, y1 = 150, 290
    prof = box(
        d,
        (60, y0, 330, y1),
        "Profile",
        ["profiles/<repo>.yaml", "build, tests, style,", "families, limits"],
        "out",
    )
    intake = box(
        d,
        (400, y0, 700, y1),
        "1 Intake",
        ["pinned commit, image", "3x baseline,", "flaky filter"],
        "stage",
    )
    cmap = box(
        d,
        (770, y0, 1070, y1),
        "2 Capability map",
        ["AST public API,", "extension points,", "coverage test map"],
        "stage",
    )
    idea = box(
        d,
        (1140, y0, 1480, y1),
        "3-5 Ideation",
        ["16 candidates, filters,", "fingerprints, diverse", "selection + reserves"],
        "stage",
    )
    spec = box(
        d,
        (1550, y0, 1860, y1),
        "6 Feature spec",
        ["requirements R1..Rn", "-> instruction.md"],
        "task",
    )
    for a, b in ((prof, intake), (intake, cmap), (cmap, idea), (idea, spec)):
        arrow(d, right(a), left(b))

    # Row 2: per task, blind builders and reconciliation.
    y0, y1 = 380, 520
    impl = box(
        d,
        (1260, y0, 1580, y1),
        "7 Implementer agent",
        ["spec only; tools in", "the task container", "-> solution.patch"],
        "blind",
    )
    tw = box(
        d,
        (880, y0, 1190, y1),
        "8 Blind test writer",
        ["spec + capability map,", "never the patch", "-> hidden tests"],
        "blind",
    )
    rec = box(
        d,
        (480, y0, 810, y1),
        "9 Reconciliation",
        ["reviewer decides from", "the spec which side", "is wrong (<= 3 rounds)"],
        "task",
    )
    pkg = box(
        d,
        (60, y0, 410, y1),
        "10 Harbor package",
        ["instruction.md, task.toml,", "environment/, solution/,", "tests/ (test.sh, grade.py)"],
        "task",
    )
    sx = (spec[0] + spec[2]) // 2
    d.line([(sx, spec[3]), (sx, y0 - 30), ((impl[0] + impl[2]) // 2, y0 - 30)], fill=LINE, width=3)
    arrow(d, ((impl[0] + impl[2]) // 2, y0 - 30), ((impl[0] + impl[2]) // 2, y0))
    d.line([(sx, y0 - 30), ((tw[0] + tw[2]) // 2, y0 - 30)], fill=LINE, width=3)
    arrow(d, ((tw[0] + tw[2]) // 2, y0 - 30), ((tw[0] + tw[2]) // 2, y0))
    d.text((1220, y0 + 60), "blind", font=font(18, bold=True), fill=(180, 83, 9), anchor="mm")
    arrow(d, left(tw), right(rec))
    d.line(
        [
            ((impl[0] + impl[2]) // 2, y1),
            ((impl[0] + impl[2]) // 2, y1 + 24),
            ((rec[0] + rec[2]) // 2, y1 + 24),
        ],
        fill=LINE,
        width=3,
    )
    arrow(d, ((rec[0] + rec[2]) // 2, y1 + 24), ((rec[0] + rec[2]) // 2, y1))
    arrow(d, left(rec), right(pkg))

    # Row 3: gauntlet and report.
    y0, y1 = 610, 790
    gates = box(
        d,
        (60, y0, 1400, y1),
        "11 Validation gauntlet (required gates, evidence/ per task)",
        [
            "G1 build at base commit   G2 nop = 0.0   G3 oracle = 1.0   G4 repeat 2x/3x   G5 fail for the right reason",
            "G6 tamper   G7 network off   G8 mutation >= 0.8   G9 three decoys < 1.0   G10 traceability",
            "G11 leak check   G12 absent upstream   G13 scope and lint",
            "fail -> back to the stage that caused it, once -> else reject; a reserve takes its place",
        ],
        "gate",
    )
    report = box(
        d,
        (1470, y0, 1860, y1),
        "12 Report + publish",
        ["report/index.html,", "EVIDENCE.md, manifest,", "tasks/<repo>-<tag>/"],
        "out",
    )
    px = (pkg[0] + pkg[2]) // 2
    arrow(d, (px, pkg[3]), (px, y0))
    arrow(d, right(gates), left(report))

    # Row 4: layers.
    y0, y1 = 850, 1000
    box(
        d,
        (60, y0, 700, y1),
        "Model layer",
        [
            "roles + prompt templates, structured output",
            "backends: Anthropic API | agent CLI | replay | mock",
            "record/replay cache (cache/llm), budget stop",
        ],
        "layer",
    )
    box(
        d,
        (760, y0, 1340, y1),
        "Execution layer",
        [
            "Docker for every test run, mutant, decoy",
            "recorded for replay (cache/exec)",
            "Harbor 0.25: organisers' nop / oracle",
        ],
        "layer",
    )
    box(
        d,
        (1400, y0, 1860, y1),
        "Judge path (no keys)",
        [
            "make reproduce: byte-identical",
            "make validate: nop 0.0, oracle 1.0",
            "scripts/check_fresh_clone.sh",
        ],
        "layer",
    )

    out.parent.mkdir(parents=True, exist_ok=True)
    img.save(out, optimize=True)


if __name__ == "__main__":
    draw(Path(sys.argv[1] if len(sys.argv) > 1 else "docs/architecture.png"))
