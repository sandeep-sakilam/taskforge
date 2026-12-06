"""Ideation and variation planner.

1. Generate at least 12 candidate feature cards spread across the profile's families and
   change kinds (one structured model call over the capability map).
2. Filter: bug fixes, new dependencies, network or credentials, unknown family/kind, size
   outside the profile limits, files that are not source files at the base commit, and
   features that already exist (static check: the proposed new public names are searched for
   as definitions or parameters in the base commit AND the latest upstream branch).
3. Fingerprint each survivor (family, change kind, new public names, touched source files,
   related test modules, assertion kinds).
4. Select the 5 most diverse candidates under hard rules: 5 different families, at least 4
   change kinds, touched-file Jaccard <= 0.5 for every pair, no shared new public name. A
   pairwise duplicate judge ("is B a reworded or renamed A?") vetoes pairs; the rest become
   ordered reserves.
"""

from __future__ import annotations

import itertools
import re
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, Field

from taskforge.capability_map import load_capability_map, render_excerpt
from taskforge.context import RunContext
from taskforge.hashing import read_json, write_json
from taskforge.issues import load_issues, prompt_issues
from taskforge.profile import Profile
from taskforge.prompts import render_prompt
from taskforge.repo import ensure_clone, fetch_branch_head, git, ls_files, show_file

AssertionKind = Literal[
    "output_text", "exception", "return_value", "side_effect", "parameter_interaction"
]
MIN_CANDIDATES = 12


class ApiItem(BaseModel):
    name: str = Field(description="Bare identifier of the new or changed public name.")
    kind: Literal["function", "class", "method", "parameter", "attribute", "setting"]
    signature: str = Field(description="Exact proposed signature or declaration.")
    importable_from: str = Field(description="Module the name is importable from.")
    is_new: bool


class Candidate(BaseModel):
    id: str = Field(description="Short kebab-case slug, unique within the list.")
    title: str
    user_story: str
    family: str
    change_kind: str
    public_api: list[ApiItem]
    new_public_names: list[str]
    files_likely_touched: list[str]
    assertion_kinds: list[AssertionKind]
    expected_source_lines: int
    why_maintainers_accept: str
    is_bug_fix: bool
    needs_new_dependency: bool
    needs_network_or_credentials: bool


class CandidateList(BaseModel):
    candidates: list[Candidate]


class GroundedCandidate(Candidate):
    inspired_by: int | None = Field(
        description="Number of the open upstream issue this candidate is based on, or null."
    )


class GroundedCandidateList(BaseModel):
    """The output schema when the run has an issue snapshot (runs without one keep the
    original schema, so their recorded calls replay unchanged)."""

    candidates: list[GroundedCandidate]


class DuplicateVerdict(BaseModel):
    reasoning: str
    is_duplicate: bool


# ---------------------------------------------------------------------------- filters

BUG_WORDS = re.compile(r"\b(fix(es|ed)?|bug|regression|crash(es)?|broken)\b", re.I)


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:48] or "task"


def name_definition_pattern(name: str) -> re.Pattern[str]:
    """A definition, parameter or attribute named `name` (not a mere mention in prose)."""
    n = re.escape(name)
    return re.compile(
        rf"(\bdef\s+{n}\b|\bclass\s+{n}\b|\b{n}\s*:\s*[\w\[\"'.|]|\b{n}\s*=|\.{n}\b|"
        rf"[\"']{n}[\"']|\bfunction\s+{n}\b|\bconst\s+{n}\b|\b{n}\s*\()"
    )


def existing_names(names: list[str], sources: dict[str, str]) -> dict[str, list[str]]:
    """For each name, the source paths that already define or use it as an identifier."""
    found: dict[str, list[str]] = {}
    for name in names:
        if len(name) < 3:
            continue
        pat = name_definition_pattern(name)
        hits = sorted(p for p, text in sources.items() if pat.search(text))
        if hits:
            found[name] = hits
    return found


def static_filter(
    cands: list[Candidate],
    profile: Profile,
    base_files: set[str],
    base_sources: dict[str, str],
    upstream_sources: dict[str, str],
    prior: list[dict[str, Any]] | None = None,
    issue_numbers: set[int] | None = None,
) -> tuple[list[Candidate], list[dict[str, Any]]]:
    """Return (kept, dropped-with-reasons). `prior` lists candidates of earlier runs on the
    same profile (see `prior_candidates`): reusing one of their ids or public names drops."""
    kept: list[Candidate] = []
    dropped: list[dict[str, Any]] = []
    seen: set[str] = set()
    prior_ids = {_slug(str(p["id"])) for p in prior or []}
    prior_names = {str(n) for p in prior or [] for n in p.get("new_public_names", [])}
    for c in cands:
        reasons: list[str] = []
        if c.is_bug_fix or BUG_WORDS.search(c.title):
            reasons.append("bug fix (out of scope)")
        if c.needs_new_dependency:
            reasons.append("needs a new dependency")
        if c.needs_network_or_credentials:
            reasons.append("needs network access or credentials")
        if c.family not in profile.family_ids:
            reasons.append(f"unknown family {c.family!r}")
        if c.change_kind not in profile.change_kind_ids:
            reasons.append(f"unknown change kind {c.change_kind!r}")
        if c.expected_source_lines < profile.limits.min_source_lines:
            reasons.append(f"too small ({c.expected_source_lines} lines)")
        if c.expected_source_lines > profile.limits.max_source_lines:
            reasons.append(f"too large ({c.expected_source_lines} lines)")
        src = [f for f in c.files_likely_touched if profile.classify_path(f) == "source"]
        if not src:
            reasons.append("touches no source file")
        missing = [f for f in src if f not in base_files]
        if missing:
            reasons.append(f"touches files that do not exist at the base commit: {missing}")
        if not c.new_public_names:
            reasons.append("adds no new public name (nothing to observe)")
        in_base = existing_names(c.new_public_names, base_sources)
        if in_base:
            reasons.append(f"already exists at the base commit: {sorted(in_base)}")
        in_upstream = existing_names(c.new_public_names, upstream_sources)
        if in_upstream and not in_base:
            reasons.append(f"already exists upstream: {sorted(in_upstream)}")
        cid = _slug(c.id)
        if cid in seen:
            reasons.append("duplicate id")
        if cid in prior_ids:
            reasons.append("same id as a candidate of an earlier run")
        reused = sorted(set(c.new_public_names) & prior_names)
        if reused:
            reasons.append(f"public names already proposed in an earlier run: {reused}")
        cited = getattr(c, "inspired_by", None)
        if cited is not None and issue_numbers is not None and cited not in issue_numbers:
            reasons.append(f"cites issue #{cited}, which is not a request in the snapshot")
        if reasons:
            dropped.append({"id": c.id, "title": c.title, "stage": "filter", "reasons": reasons})
            continue
        seen.add(cid)
        kept.append(c.model_copy(update={"id": cid}))
    return kept, dropped


# ------------------------------------------------------------------------ fingerprints


def fingerprint(
    c: Candidate, profile: Profile, source_to_tests: dict[str, list[str]]
) -> dict[str, Any]:
    src = sorted({f for f in c.files_likely_touched if profile.classify_path(f) == "source"})
    tests = sorted({t for f in src for t in source_to_tests.get(f, [])[:3]})
    return {
        "family": c.family,
        "change_kind": c.change_kind,
        "public_names": sorted(set(c.new_public_names)),
        "files": src,
        "test_modules": tests,
        "assertion_kinds": sorted(set(c.assertion_kinds)),
    }


def jaccard(a: list[str] | set[str], b: list[str] | set[str]) -> float:
    sa, sb = set(a), set(b)
    if not sa and not sb:
        return 0.0
    return len(sa & sb) / len(sa | sb)


def pair_ok(fa: dict[str, Any], fb: dict[str, Any], max_file_jaccard: float = 0.5) -> bool:
    if fa["family"] == fb["family"]:
        return False
    if jaccard(fa["files"], fb["files"]) > max_file_jaccard:
        return False
    return not set(fa["public_names"]) & set(fb["public_names"])


def distance(fa: dict[str, Any], fb: dict[str, Any]) -> float:
    return (
        (1 - jaccard(fa["files"], fb["files"]))
        + (1 - jaccard(fa["test_modules"], fb["test_modules"]))
        + 0.5 * (1 - jaccard(fa["assertion_kinds"], fb["assertion_kinds"]))
        + (0.5 if fa["change_kind"] != fb["change_kind"] else 0.0)
    )


def select_diverse(
    fps: dict[str, dict[str, Any]],
    k: int = 5,
    min_kinds: int = 4,
    vetoed: set[frozenset[str]] | None = None,
) -> list[str] | None:
    """The k ids maximising total pairwise distance under the hard rules (exhaustive)."""
    vetoed = vetoed or set()
    ids = sorted(fps)
    best: tuple[float, list[str]] | None = None
    ok_pair = {
        frozenset((a, b)): pair_ok(fps[a], fps[b]) and frozenset((a, b)) not in vetoed
        for a, b in itertools.combinations(ids, 2)
    }
    for combo in itertools.combinations(ids, k):
        if len({fps[i]["change_kind"] for i in combo}) < min_kinds:
            continue
        if not all(ok_pair[frozenset(p)] for p in itertools.combinations(combo, 2)):
            continue
        score = sum(distance(fps[a], fps[b]) for a, b in itertools.combinations(combo, 2))
        if best is None or score > best[0] + 1e-9:
            best = (score, list(combo))
    return best[1] if best else None


def rank_reserves(fps: dict[str, dict[str, Any]], selected: list[str]) -> list[str]:
    """Remaining candidates, best first by mean distance to the selected set."""
    rest = [i for i in sorted(fps) if i not in selected]

    def score(i: str) -> float:
        return sum(distance(fps[i], fps[s]) for s in selected) / max(len(selected), 1)

    return sorted(rest, key=lambda i: (-score(i), i))


def card_text(c: Candidate) -> str:
    api = "; ".join(f"{a.signature} ({a.importable_from})" for a in c.public_api)
    return f"Title: {c.title}\nStory: {c.user_story}\nPublic API: {api}"


# ---------------------------------------------------------------------------- stage


def _sources(repo: Path, commit: str, profile: Profile) -> dict[str, str]:
    out: dict[str, str] = {}
    for path in ls_files(repo, commit):
        if profile.classify_path(path) == "source":
            text = show_file(repo, commit, path)
            if text is not None:
                out[path] = text
    return out


def _changelog_head(repo: Path, commit: str, profile: Profile, lines: int = 60) -> str:
    if not profile.changelog_file:
        return "(no changelog)"
    text = show_file(repo, commit, profile.changelog_file) or ""
    return "\n".join(text.splitlines()[:lines])


def upstream_head(ctx: RunContext) -> str:
    """Latest upstream branch commit; recorded once per run so replays use the same one."""
    path = ctx.run_dir / "upstream.json"
    if path.is_file():
        value = read_json(path)
        return str(value["commit"])
    repo = ensure_clone(ctx.profile.repo_url, ctx.repo_dir, ctx.profile.base_commit)
    commit = fetch_branch_head(repo, ctx.profile.upstream_branch)
    write_json(path, {"branch": ctx.profile.upstream_branch, "commit": commit})
    return commit


PRIOR_FILE = "prior.json"


def prior_candidates(root: Path, profile: Profile, run_id: str) -> list[dict[str, Any]]:
    """Candidates ideated by earlier runs of the same profile and base commit, in run order:
    a later run is told about them (and filters them out) so it explores new ground instead
    of repeating, through the cache, what an earlier run already proposed."""
    out: list[dict[str, Any]] = []
    for run_dir in sorted((root / "runs").glob("*")):
        cands = run_dir / "ideation" / "candidates.json"
        manifest = run_dir / "manifest.json"
        if run_dir.name == run_id or not (cands.is_file() and manifest.is_file()):
            continue
        meta = read_json(manifest)
        if meta.get("profile") != profile.name or meta.get("base_commit") != profile.base_commit:
            continue
        for c in read_json(cands):
            out.append(
                {
                    "run": run_dir.name,
                    "id": c["id"],
                    "title": c["title"],
                    "new_public_names": list(c.get("new_public_names", [])),
                }
            )
    return out


def record_prior(ctx: RunContext) -> list[dict[str, Any]]:
    """Write runs/<run>/prior.json once (a recorded input of the run, so replays render the
    same prompt) and return it."""
    path = ctx.run_dir / PRIOR_FILE
    if not path.is_file():
        write_json(path, prior_candidates(ctx.root, ctx.profile, ctx.run_id))
    return list(read_json(path))


def load_prior(run_dir: Path) -> list[dict[str, Any]]:
    path = run_dir / PRIOR_FILE
    return list(read_json(path)) if path.is_file() else []


def run_ideation(ctx: RunContext, count: int = 16, k: int = 5) -> dict[str, Any]:
    profile = ctx.profile
    out_dir = ctx.stage_dir("ideation")
    repo = ensure_clone(profile.repo_url, ctx.repo_dir, profile.base_commit)
    upstream = upstream_head(ctx)
    if git(repo, "cat-file", "-t", upstream, check=False).strip() != "commit":
        git(repo, "fetch", "-q", "origin", upstream)
    cmap = load_capability_map(ctx.run_dir)
    prior = load_prior(ctx.run_dir)
    snapshot = load_issues(ctx.run_dir)
    requests = prompt_issues(snapshot)
    prompt = render_prompt(
        "ideation",
        prior=prior,
        issues=requests,
        count=count,
        repo_url=profile.repo_url,
        base_ref=profile.base_ref,
        families=profile.feature_families,
        change_kinds=profile.change_kinds,
        max_per_family=max(
            2, (count + len(profile.feature_families) - 1) // len(profile.feature_families)
        ),
        min_lines=max(profile.limits.min_source_lines, 10),
        max_lines=profile.limits.max_source_lines,
        base_changelog=_changelog_head(repo, profile.base_commit, profile),
        upstream_changelog=_changelog_head(repo, upstream, profile),
        style_notes=profile.style_notes,
        capability_map=render_excerpt(cmap, include_methods=True, max_chars=45_000),
    )
    system = render_prompt("ideation_system", repo_url=profile.repo_url)
    tags = {"stage": "ideation"}
    cands: list[Candidate]
    if requests:
        grounded = ctx.models.structured(
            "ideation", system, prompt, GroundedCandidateList, tags=tags, max_tokens=64000
        )
        cands = list(grounded.candidates)
    else:
        plain = ctx.models.structured(
            "ideation", system, prompt, CandidateList, tags=tags, max_tokens=64000
        )
        cands = list(plain.candidates)
    write_json(out_dir / "candidates.json", [c.model_dump() for c in cands])
    if len(cands) < MIN_CANDIDATES:
        raise RuntimeError(f"ideation produced {len(cands)} candidates, need {MIN_CANDIDATES}")

    base_files = set(ls_files(repo, profile.base_commit))
    kept, dropped = static_filter(
        cands,
        profile,
        base_files,
        _sources(repo, profile.base_commit, profile),
        _sources(repo, upstream, profile),
        prior,
        {int(i["number"]) for i in requests} if requests else None,
    )
    fps = {c.id: fingerprint(c, profile, cmap["tests"]["source_to_tests"]) for c in kept}
    by_id = {c.id: c for c in kept}

    vetoed: set[frozenset[str]] = set()
    judgements: list[dict[str, Any]] = []
    judged: dict[frozenset[str], bool] = {}
    selected: list[str] | None = None
    # A repository whose code sits in few files (jsoncpp: value, reader, writer) may not
    # have k candidates that pairwise touch different enough files; then the largest
    # smaller set that meets every rule is selected (and recorded as such).
    size = k
    for size in range(k, 1, -1):
        for _round in range(10):
            selected = select_diverse(fps, k=size, min_kinds=min(4, size), vetoed=vetoed)
            if selected is None:
                break
            new_veto = False
            for a, b in itertools.combinations(selected, 2):
                pair = frozenset((a, b))
                if pair not in judged:
                    verdict = ctx.models.structured(
                        "duplicate_judge",
                        "You judge whether two generated coding tasks are meaningfully different.",
                        render_prompt(
                            "duplicate_judge", a=card_text(by_id[a]), b=card_text(by_id[b])
                        ),
                        DuplicateVerdict,
                        tags={"stage": "selection"},
                        max_tokens=4000,
                    )
                    judged[pair] = verdict.is_duplicate
                    judgements.append(
                        {
                            "a": a,
                            "b": b,
                            "is_duplicate": verdict.is_duplicate,
                            "reasoning": verdict.reasoning,
                        }
                    )
                if judged[pair]:
                    vetoed.add(pair)
                    new_veto = True
            if not new_veto:
                break
        if selected is not None:
            break
    if selected is None:
        raise RuntimeError(
            f"no set of 2 or more candidates satisfies the variation rules "
            f"({len(kept)} candidates survived filtering)"
        )
    reserves = rank_reserves(fps, selected)
    record = {
        "upstream_commit": upstream,
        "generated": len(cands),
        "after_filter": len(kept),
        "dropped": dropped,
        "fingerprints": fps,
        "selected": selected,
        "reserves": reserves,
        "duplicate_judgements": judgements,
        "cards": {c.id: c.model_dump() for c in kept},
    }
    if size < k:
        record["selection_size"] = {"wanted": k, "selected": size}
    write_json(out_dir / "selection.json", record)
    return record


def load_selection(run_dir: Path) -> dict[str, Any]:
    value = read_json(run_dir / "ideation" / "selection.json")
    assert isinstance(value, dict)
    return value
