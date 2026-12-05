"""Variation proof: measured fingerprints of accepted tasks and their pairwise similarity."""

from __future__ import annotations

import itertools
import re
from pathlib import Path
from typing import Any

from taskforge.capability_map import load_capability_map
from taskforge.ideation import jaccard
from taskforge.implementer import patch_paths
from taskforge.profile import Profile
from taskforge.spec import load_spec

FILE_LIMIT = 0.5
STOP = {
    "the", "a", "an", "and", "or", "of", "to", "is", "in", "on", "for", "with", "be", "it",
    "that", "this", "as", "by", "when", "are", "not", "if", "its", "at", "from", "must",
    "no", "any", "each", "same", "than", "into", "so", "only", "also",
}  # fmt: skip


def words(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z_][a-z0-9_]+", text.lower()) if w not in STOP}


def measured_fingerprint(
    run_dir: Path, profile: Profile, task_id: str, patch: str
) -> dict[str, Any]:
    """What the finished task actually touches (not what ideation predicted)."""
    spec = load_spec(run_dir, task_id)
    files = sorted(p for p in patch_paths(patch) if profile.classify_path(p) == "source")
    cmap = load_capability_map(run_dir)
    by_source: dict[str, list[str]] = cmap.get("tests", {}).get("source_to_tests", {})
    test_modules = sorted({t for f in files for t in by_source.get(f, [])[:3]})
    return {
        "id": task_id,
        "title": spec.title,
        "family": spec.family,
        "change_kind": spec.change_kind,
        "files": files,
        "public_names": sorted({a.name for a in spec.public_api}),
        "test_modules": test_modules,
        "requirement_words": sorted(words(" ".join(r.text for r in spec.requirements))),
    }


def similarity(a: dict[str, Any], b: dict[str, Any]) -> dict[str, float]:
    return {
        "files": round(jaccard(a["files"], b["files"]), 3),
        "public_names": round(jaccard(a["public_names"], b["public_names"]), 3),
        "test_modules": round(jaccard(a["test_modules"], b["test_modules"]), 3),
        "requirements": round(jaccard(a["requirement_words"], b["requirement_words"]), 3),
    }


def differs_note(a: dict[str, Any], b: dict[str, Any]) -> str:
    shared_files = sorted(set(a["files"]) & set(b["files"]))
    parts = [
        f"{a['family']} vs {b['family']}",
        f"{a['change_kind']} vs {b['change_kind']}",
        f"new names {', '.join(a['public_names']) or '-'} vs {', '.join(b['public_names']) or '-'}",
        f"shared files: {', '.join(shared_files) if shared_files else 'none'}",
    ]
    return "; ".join(parts)


def variation_report(
    fps: list[dict[str, Any]], judgements: list[dict[str, Any]] | None = None
) -> dict[str, Any]:
    """Pairwise matrix, rule checks and the family / change-kind grid."""
    judged = {frozenset((j["a"], j["b"])): j for j in (judgements or []) if "a" in j and "b" in j}
    pairs = []
    for a, b in itertools.combinations(fps, 2):
        sim = similarity(a, b)
        j = judged.get(frozenset((a["id"], b["id"])))
        pairs.append(
            {
                "a": a["id"],
                "b": b["id"],
                **sim,
                "shared_names": sorted(set(a["public_names"]) & set(b["public_names"])),
                "duplicate_judge": None if j is None else bool(j["is_duplicate"]),
                "note": differs_note(a, b),
            }
        )
    families = [f["family"] for f in fps]
    kinds = [f["change_kind"] for f in fps]
    rules = {
        "distinct_families": len(set(families)) == len(families),
        "change_kinds_at_least_4": len(set(kinds)) >= min(4, len(fps)),
        "file_jaccard_at_most_0.5": all(p["files"] <= FILE_LIMIT for p in pairs),
        "no_shared_public_names": all(not p["shared_names"] for p in pairs),
        "duplicate_judge_all_no": all(p["duplicate_judge"] is not True for p in pairs),
    }
    grid: dict[str, dict[str, list[str]]] = {}
    for f in fps:
        grid.setdefault(f["family"], {}).setdefault(f["change_kind"], []).append(f["id"])
    return {"tasks": fps, "pairs": pairs, "rules": rules, "grid": grid}
