"""Git helpers: clone at a commit, worktrees, diffs."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path


class GitError(RuntimeError):
    pass


def git(cwd: Path, *args: str, check: bool = True, input_text: str | None = None) -> str:
    proc = subprocess.run(
        ["git", "-c", "core.quotepath=off", *args],
        cwd=cwd,
        capture_output=True,
        text=True,
        input=input_text,
        check=False,
    )
    if check and proc.returncode != 0:
        raise GitError(f"git {' '.join(args)} failed in {cwd}:\n{proc.stderr.strip()}")
    return proc.stdout


def ensure_clone(url: str, dest: Path, commit: str) -> Path:
    """Make `dest` a clone of `url` that contains `commit` (fetched if missing)."""
    if not (dest / ".git").is_dir():
        dest.parent.mkdir(parents=True, exist_ok=True)
        if dest.exists():
            shutil.rmtree(dest)
        git(dest.parent, "clone", "-q", "--no-checkout", url, dest.name)
    present = subprocess.run(
        ["git", "cat-file", "-e", f"{commit}^{{commit}}"], cwd=dest, capture_output=True
    )
    if present.returncode != 0:
        git(dest, "fetch", "-q", "origin", commit)
    return dest


def fetch_branch_head(repo: Path, branch: str) -> str:
    """Fetch `origin/<branch>` and return its commit hash."""
    git(repo, "fetch", "-q", "origin", f"{branch}:refs/remotes/origin/{branch}")
    return git(repo, "rev-parse", f"refs/remotes/origin/{branch}").strip()


def checkout_tree(repo: Path, commit: str, dest: Path) -> Path:
    """A clean working tree of `commit` at `dest` (a git worktree, detached)."""
    if dest.exists():
        remove_worktree(repo, dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    git(repo, "worktree", "add", "-q", "--detach", str(dest), commit)
    head = git(dest, "rev-parse", "HEAD").strip()
    if head != commit:
        raise GitError(f"worktree at {dest} is on {head}, expected {commit}")
    return dest


def remove_worktree(repo: Path, dest: Path) -> None:
    subprocess.run(
        ["git", "worktree", "remove", "--force", str(dest)], cwd=repo, capture_output=True
    )
    if dest.exists():
        shutil.rmtree(dest, ignore_errors=True)
    subprocess.run(["git", "worktree", "prune"], cwd=repo, capture_output=True)


def diff_worktree(tree: Path) -> str:
    """Unified diff of all changes (including new files) against HEAD."""
    git(tree, "add", "-A")
    out = git(tree, "diff", "--cached", "--binary", "--no-color", "--no-ext-diff", "HEAD")
    git(tree, "reset", "-q")
    return out


def apply_patch(tree: Path, patch: str) -> None:
    if patch.strip():
        git(tree, "apply", "--whitespace=nowarn", "-", input_text=patch)


def show_file(repo: Path, commit: str, path: str) -> str | None:
    proc = subprocess.run(
        ["git", "show", f"{commit}:{path}"], cwd=repo, capture_output=True, text=True
    )
    return proc.stdout if proc.returncode == 0 else None


def ls_files(repo: Path, commit: str) -> list[str]:
    return git(repo, "ls-tree", "-r", "--name-only", commit).splitlines()
