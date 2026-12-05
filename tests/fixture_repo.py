"""Build the fixture git repository and its profile deterministically."""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

import yaml

FIXTURES = Path(__file__).resolve().parent / "fixtures"
_ENV = {
    "GIT_AUTHOR_NAME": "Fixture",
    "GIT_AUTHOR_EMAIL": "fixture@example.com",
    "GIT_COMMITTER_NAME": "Fixture",
    "GIT_COMMITTER_EMAIL": "fixture@example.com",
    "GIT_AUTHOR_DATE": "2026-01-01T00:00:00+00:00",
    "GIT_COMMITTER_DATE": "2026-01-01T00:00:00+00:00",
}


def make_fixture_repo(dest: Path) -> tuple[Path, str]:
    """Copy tests/fixtures/minirepo to `dest` as a one-commit git repo; return (path, commit)."""
    if dest.exists():
        shutil.rmtree(dest)
    shutil.copytree(FIXTURES / "minirepo", dest)
    env = {**os.environ, **_ENV}

    def run(*args: str) -> str:
        return subprocess.run(
            ["git", *args], cwd=dest, env=env, check=True, capture_output=True, text=True
        ).stdout

    run("init", "-q", "-b", "main")
    run("add", "-A")
    run("commit", "-q", "-m", "minirepo 1.0.0")
    run("tag", "1.0.0")
    return dest, run("rev-parse", "HEAD").strip()


def make_fixture_profile(tmp: Path) -> tuple[Path, Path, str]:
    """Create the fixture repo and a profile pointing at it; return (profile, repo, commit)."""
    repo, commit = make_fixture_repo(tmp / "minirepo-src")
    data = yaml.safe_load((FIXTURES / "minirepo.yaml").read_text())
    data["repo_url"] = f"file://{repo}"
    data["base_commit"] = commit
    profile = tmp / "minirepo.yaml"
    profile.write_text(yaml.safe_dump(data, sort_keys=False))
    return profile, repo, commit
