"""Run manifest, static HTML report and EVIDENCE.md for a run."""

from __future__ import annotations

import datetime as dt
import importlib.metadata
import subprocess
from collections import Counter
from pathlib import Path
from typing import Any

from taskforge import __version__
from taskforge.context import RunContext
from taskforge.environment import render_template
from taskforge.gates import load_gate
from taskforge.hashing import read_json, write_json
from taskforge.ideation import load_selection
from taskforge.issues import grounding, load_issues
from taskforge.models.client import DEFAULT_ROLES
from taskforge.package import task_slug, tasks_root
from taskforge.variation import measured_fingerprint, variation_report

GATES = [f"G{i}" for i in range(1, 14)]
GATE_NAMES = {
    "G1": "Build",
    "G2": "Baseline (nop)",
    "G3": "Oracle",
    "G4": "Repeatability",
    "G5": "Fail for the right reason",
    "G6": "Tamper",
    "G7": "Network off",
    "G8": "Mutation",
    "G9": "Decoys",
    "G10": "Traceability",
    "G11": "Leak",
    "G12": "Upstream absence",
    "G13": "Scope",
}


def _now() -> str:
    return dt.datetime.now(dt.UTC).replace(microsecond=0).isoformat()


def _first_record(run_dir: Path) -> str:
    """When the run started: the oldest stage record, or now."""
    stamps = [p.stat().st_mtime for p in run_dir.glob("*/*.json")]
    if not stamps:
        return _now()
    return dt.datetime.fromtimestamp(min(stamps), dt.UTC).replace(microsecond=0).isoformat()


def _git_head(root: Path) -> str | None:
    proc = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=root, capture_output=True, text=True, check=False
    )
    return proc.stdout.strip() or None


def _image_id(tag: str) -> str | None:
    try:
        proc = subprocess.run(
            ["docker", "image", "inspect", "--format", "{{.Id}}", tag],
            capture_output=True,
            text=True,
            check=False,
            timeout=30,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    return proc.stdout.strip() or None


def _harbor_version() -> str | None:
    try:
        return importlib.metadata.version("harbor")
    except importlib.metadata.PackageNotFoundError:
        return None


def _read(path: Path) -> Any:
    return read_json(path) if path.is_file() else None


def write_manifest(ctx: RunContext, started: str | None = None) -> dict[str, Any]:
    """runs/<run-id>/manifest.json, keeping the first recorded start time and image ids."""
    path = ctx.run_dir / "manifest.json"
    old: dict[str, Any] = _read(path) or {}
    cost = _read(ctx.run_dir / "cost.json") or {}
    upstream = _read(ctx.run_dir / "upstream.json") or {}
    image_id = _image_id(ctx.env_image) or old.get("images", {}).get(ctx.env_image)
    manifest = {
        "taskforge_version": __version__,
        "taskforge_commit": _git_head(ctx.root),
        "run_id": ctx.run_id,
        "profile": ctx.profile.name,
        "profile_hash": ctx.profile_hash,
        "repo": ctx.profile.repo_url,
        "base_ref": ctx.profile.base_ref,
        "base_commit": ctx.profile.base_commit,
        "upstream": upstream,
        "base_image": f"{ctx.profile.environment.base_image}@"
        f"{ctx.profile.environment.base_image_digest}",
        "images": {ctx.env_image: image_id},
        "harbor_version": _harbor_version() or old.get("harbor_version"),
        "models": {
            role: {"model": m, "effort": e, "thinking": "adaptive"}
            for role, (m, e) in sorted(DEFAULT_ROLES.items())
        },
        "seed": "none: candidate order and selection are deterministic; model outputs are "
        "recorded and replayed",
        "started_at": old.get("started_at") or started or _first_record(ctx.run_dir),
        "finished_at": _now(),
        "cost_usd": cost.get("recorded_usd"),
        "live_cost_usd": cost.get("live_usd"),
        "calls": cost.get("calls"),
        "input_tokens": cost.get("input_tokens"),
        "output_tokens": cost.get("output_tokens"),
    }
    write_json(path, manifest)
    return manifest


def _gate(task_dir: Path, gate: str) -> dict[str, Any] | None:
    g = load_gate(task_dir, gate)
    return None if g is None else g.to_json()


def task_row(ctx: RunContext, task_id: str, task_dir: Path, link_root: str) -> dict[str, Any]:
    gates = {g: _gate(task_dir, g) for g in GATES}
    status = _read(ctx.run_dir / "tasks" / task_id / "status.json") or {}
    g4 = (gates["G4"] or {}).get("data", {})
    g8 = (gates["G8"] or {}).get("data", {})
    g9 = (gates["G9"] or {}).get("data", {}).get("decoys", [])
    g12 = (gates["G12"] or {}).get("data", {})
    cost = _read(ctx.run_dir / "cost.json") or {}
    task_cost = sum(
        float(e["cost_usd"]) for e in cost.get("entries", []) if e.get("tag_task") == task_id
    )
    meta_spec = _read(ctx.run_dir / "tasks" / task_id / "spec.json") or {}
    return {
        "id": task_id,
        "title": meta_spec.get("title", task_id),
        "family": meta_spec.get("family"),
        "change_kind": meta_spec.get("change_kind"),
        "state": status.get("state", "unknown"),
        "reason": status.get("reason"),
        "nop": ((gates["G2"] or {}).get("data") or {}).get("reward"),
        "oracle": ((gates["G3"] or {}).get("data") or {}).get("reward"),
        "repeats": {a: [r.get("reward") for r in g4.get(a, [])] for a in ("nop", "oracle")},
        "mutation": g8.get("score"),
        "mutation_counts": f"{g8.get('killed', '?')}/{g8.get('total', '?')}",
        "decoys": [
            {"requirement": d["requirement"], "score": d.get("score"), "caught": d.get("caught")}
            for d in g9
        ],
        "upstream": f"{len(g12.get('passing', []))} pass" if g12 else None,
        "upstream_commit": (g12.get("upstream") or {}).get("commit"),
        "gates": {g: (v["passed"] if v else None) for g, v in gates.items()},
        "gate_details": {g: (v["detail"] if v else "not run") for g, v in gates.items()},
        "cost_usd": round(task_cost, 2),
        "seconds": status.get("seconds"),
        "link": f"{link_root}/{task_slug(task_id)}",
        "history": status.get("history", []),
        "rounds": [
            f"round {h['round']} failed "
            + (", ".join(g for g, ok in sorted(h["gates"].items()) if not ok) or "nothing")
            for h in status.get("history", [])
        ],
    }


def funnel(ctx: RunContext, rows: list[dict[str, Any]]) -> dict[str, Any]:
    selection = load_selection(ctx.run_dir)
    drops = Counter(
        r for d in selection.get("dropped", []) for r in d.get("reasons", ["unspecified"])
    )
    attempted = [r for r in rows]
    reached = [r for r in rows if r["history"]]
    per_gate = {g: sum(1 for r in reached if r["gates"].get(g)) for g in GATES}
    return {
        "generated": selection.get("generated"),
        "after_filter": selection.get("after_filter"),
        "drop_reasons": dict(drops.most_common()),
        "dropped": selection.get("dropped", []),
        "attempted": len(attempted),
        "reached_gauntlet": len(reached),
        "per_gate": per_gate,
        "accepted": sum(1 for r in rows if r["state"] == "accepted"),
        "rejected": [
            {"id": r["id"], "reason": r["reason"]} for r in rows if r["state"] == "rejected"
        ],
    }


def calibration_summary(run_dir: Path) -> dict[str, Any]:
    """The recorded difficulty calibration of a run ({} when not calibrated)."""
    from taskforge.calibration import calibration_dir, load_calibration

    data = load_calibration(run_dir)
    if not data:
        return {}
    ledger = _read(calibration_dir(run_dir) / "cost.json") or {}
    attempts = []
    for task_id, entry in sorted(data["tasks"].items()):
        for n in range(1, int(entry["k"]) + 1):
            record = _read(calibration_dir(run_dir) / task_id / f"attempt{n}.json")
            if record and "triage" in record:
                attempts.append({"task": task_id, "attempt": n, **record["triage"]})
    return {
        "k": data["k"],
        "tasks": data["tasks"],
        "failures": attempts,
        "cost_usd": round(float(ledger.get("recorded_usd", ledger.get("live_usd", 0.0))), 2),
    }


def build_report(
    ctx: RunContext,
    *,
    published: bool = False,
    evidence_path: Path | None = None,
) -> dict[str, Any]:
    """Collect everything about a run and write report/index.html (and EVIDENCE.md)."""
    from taskforge.pipeline import package_dir

    manifest = _read(ctx.run_dir / "manifest.json") or write_manifest(ctx)
    pipeline = _read(ctx.run_dir / "pipeline.json") or {"accepted": [], "rejected": []}
    task_ids = [*pipeline.get("accepted", []), *pipeline.get("rejected", [])]
    root = tasks_root(ctx.profile, ctx.root)
    rows = []
    for tid in task_ids:
        in_tasks = published and (root / task_slug(tid)).is_dir()
        task_dir = root / task_slug(tid) if in_tasks else package_dir(ctx, tid)
        link_root = (
            root.relative_to(ctx.root).as_posix()
            if in_tasks
            else (ctx.run_dir / "packages").relative_to(ctx.root).as_posix()
        )
        rows.append(task_row(ctx, tid, task_dir, link_root))
    accepted = [r for r in rows if r["state"] == "accepted"]
    selection = load_selection(ctx.run_dir)
    fps = []
    for r in accepted:
        task_dir = (
            root / task_slug(r["id"])
            if published and (root / task_slug(r["id"])).is_dir()
            else package_dir(ctx, r["id"])
        )
        patch = (task_dir / "solution" / "solution.patch").read_text(encoding="utf-8")
        fps.append(measured_fingerprint(ctx.run_dir, ctx.profile, r["id"], patch))
    variation = variation_report(fps, selection.get("duplicate_judgements"))
    data = {
        "manifest": manifest,
        "rows": rows,
        "accepted": accepted,
        "funnel": funnel(ctx, rows),
        "variation": variation,
        "gates": GATES,
        "gate_names": GATE_NAMES,
        "total_cost": round(sum(r["cost_usd"] for r in rows), 2),
        "calibration": calibration_summary(ctx.run_dir),
        "grounding": grounding(selection.get("cards", {}), load_issues(ctx.run_dir)),
    }
    out = ctx.run_dir / "report"
    out.mkdir(parents=True, exist_ok=True)
    write_json(out / "report.json", data)
    (out / "index.html").write_text(
        render_template("report.html.j2", trim=True, **data), encoding="utf-8"
    )
    if evidence_path is not None:
        evidence_path.write_text(
            render_template(
                "evidence.md.j2",
                trim=True,
                report_path=(out / "index.html").relative_to(ctx.root).as_posix(),
                **data,
            ),
            encoding="utf-8",
        )
    return data
