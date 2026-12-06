"""Issue-grounded ideation (F21).

An optional snapshot of the upstream repository's open issues is given to ideation as
inspiration: real requests users made, so candidates look like features a maintainer would
plausibly receive. The snapshot is a recorded input of the run (`runs/<run>/issues.json`,
written once), so replay renders the same prompt without network access.

Grounding changes where ideas come from, nothing else. Every candidate still goes through
the same filters (its new public names must not exist at base or upstream) and every task
through G12 (its hidden tests must fail on the latest upstream commit). An open request is
by definition not yet implemented, but it may be in flight, and G12 is what proves absence.

Issue text is data written by third parties. It is shown to the ideation model as titles
and labels only (bodies are kept in the snapshot for the reader, not put in the prompt),
fenced as untrusted, and a candidate may cite at most one issue number from the snapshot.
"""

from __future__ import annotations

import json
import os
import re
import ssl
import urllib.request
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from pydantic import BaseModel

from taskforge.hashing import read_json, write_json

ISSUES_FILE = "issues.json"
# Issue types and title words that mark a report of broken behaviour, not a request.
NOT_REQUEST_TYPES = {"bug", "task"}
NOT_REQUEST_TITLE = re.compile(
    r"\b(fails?|broken|bug|crash(es)?|error|throws|mangles?|doesn'?t|does not|isn'?t|"
    r"regression|meta issue|wip|remove deprecated|document|documentation|tutorial|"
    r"glossary|rewrite)\b",
    re.I,
)
MAX_PROMPT_ISSUES = 60
API = "https://api.github.com"


class Issue(BaseModel):
    number: int
    title: str
    labels: list[str] = []
    type: str | None = None
    url: str = ""
    body: str = ""


class IssueSnapshot(BaseModel):
    repo_url: str
    fetched_at: str
    source: str
    issues: list[Issue]


def _owner_repo(repo_url: str) -> str:
    m = re.match(r"https://github\.com/([^/]+/[^/.]+)", repo_url)
    if not m:
        raise ValueError(f"not a GitHub repository URL: {repo_url}")
    return m.group(1)


def _ssl_context() -> ssl.SSLContext:
    ctx = ssl.create_default_context()
    extra = os.environ.get("TASKFORGE_EXTRA_CA_FILE")
    if extra and Path(extra).is_file():
        ctx.load_verify_locations(cafile=extra)
    return ctx


def fetch_issues(repo_url: str, limit: int = 200) -> IssueSnapshot:
    """Open issues (not pull requests) from the GitHub REST API, newest first. A token in
    GITHUB_TOKEN is used when set (it only raises the rate limit; public data needs none)."""
    repo = _owner_repo(repo_url)
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "taskforge"}
    token = os.environ.get("GITHUB_TOKEN")
    if token:
        headers["Authorization"] = f"Bearer {token}"
    issues: list[Issue] = []
    page = 1
    while len(issues) < limit:
        url = f"{API}/repos/{repo}/issues?state=open&per_page=100&page={page}"
        req = urllib.request.Request(url, headers=headers)
        with urllib.request.urlopen(req, timeout=30, context=_ssl_context()) as resp:
            items = json.loads(resp.read().decode("utf-8"))
        if not items:
            break
        for item in items:
            if "pull_request" in item:
                continue
            kind = item.get("type") or {}
            issues.append(
                Issue(
                    number=int(item["number"]),
                    title=str(item["title"]),
                    labels=[str(lb["name"]) for lb in item.get("labels", [])],
                    type=kind.get("name") if isinstance(kind, dict) else None,
                    url=str(item.get("html_url", "")),
                    body=str(item.get("body") or "")[:500],
                )
            )
        page += 1
    return IssueSnapshot(
        repo_url=repo_url,
        fetched_at=datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        source=f"{API}/repos/{repo}/issues?state=open",
        issues=issues[:limit],
    )


def load_snapshot_file(path: Path) -> IssueSnapshot:
    return IssueSnapshot.model_validate(read_json(path))


def is_request(issue: Issue | dict[str, Any]) -> bool:
    """A feature request rather than a bug report, chore or documentation issue."""
    i = issue if isinstance(issue, Issue) else Issue.model_validate(issue)
    if (i.type or "").lower() in NOT_REQUEST_TYPES:
        return False
    if any(lb.lower() in {"bug", "docs", "documentation"} for lb in i.labels):
        return False
    return not NOT_REQUEST_TITLE.search(i.title)


def record_issues(run_dir: Path, snapshot: IssueSnapshot) -> IssueSnapshot:
    """Write runs/<run>/issues.json once (a recorded input) and return what is recorded."""
    path = run_dir / ISSUES_FILE
    if not path.is_file():
        run_dir.mkdir(parents=True, exist_ok=True)
        write_json(path, snapshot.model_dump())
    return load_snapshot_file(path)


def load_issues(run_dir: Path) -> IssueSnapshot | None:
    path = run_dir / ISSUES_FILE
    return load_snapshot_file(path) if path.is_file() else None


def prompt_issues(snapshot: IssueSnapshot | None) -> list[dict[str, Any]]:
    """The feature requests of a snapshot as the ideation prompt shows them: number, title
    (one line, at most 160 characters) and labels."""
    if snapshot is None:
        return []
    out = []
    for i in snapshot.issues:
        if not is_request(i):
            continue
        title = " ".join(i.title.split())[:160]
        out.append({"number": i.number, "title": title, "labels": i.labels})
    return out[:MAX_PROMPT_ISSUES]


def grounding(cards: dict[str, dict[str, Any]], snapshot: IssueSnapshot | None) -> dict[str, Any]:
    """For the report: which candidates cite which issue."""
    if snapshot is None:
        return {}
    by_number = {i.number: i for i in snapshot.issues}
    cited = {
        cid: by_number[int(c["inspired_by"])]
        for cid, c in cards.items()
        if c.get("inspired_by") is not None and int(c["inspired_by"]) in by_number
    }
    return {
        "source": snapshot.source,
        "fetched_at": snapshot.fetched_at,
        "requests": len(prompt_issues(snapshot)),
        "open_issues": len(snapshot.issues),
        "cited": {
            cid: {"number": i.number, "title": i.title, "url": i.url} for cid, i in cited.items()
        },
    }
