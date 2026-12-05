"""Task environment images: render the Dockerfile from a profile and build it."""

from __future__ import annotations

import shutil
import subprocess
import tempfile
from pathlib import Path

from jinja2 import Environment, PackageLoader, StrictUndefined

from taskforge.hashing import sha256_text
from taskforge.profile import Profile

_JINJA = Environment(
    loader=PackageLoader("taskforge", "templates"),
    undefined=StrictUndefined,
    keep_trailing_newline=True,
    autoescape=False,
)


_JINJA_TRIM = Environment(
    loader=PackageLoader("taskforge", "templates"),
    undefined=StrictUndefined,
    keep_trailing_newline=True,
    autoescape=False,
    trim_blocks=True,
    lstrip_blocks=True,
)


def render_template(template: str, trim: bool = False, **context: object) -> str:
    env = _JINJA_TRIM if trim else _JINJA
    return env.get_template(template).render(**context)


def render_dockerfile(profile: Profile, commit: str | None = None, ref: str | None = None) -> str:
    """The task environment Dockerfile for the profile (optionally at another commit)."""
    return render_dockerfile_with(profile, commit=commit, ref=ref)


def render_dockerfile_with(
    profile: Profile,
    commit: str | None = None,
    ref: str | None = None,
    extra_install: list[str] | None = None,
) -> str:
    """Dockerfile with optional extra install commands (analysis images, not tasks)."""
    env = profile.environment
    return render_template(
        "Dockerfile.j2",
        repo_url=profile.repo_url,
        base_ref=ref or profile.base_ref,
        base_commit=commit or profile.base_commit,
        base_image=env.base_image,
        base_image_digest=env.base_image_digest,
        system_packages=env.system_packages,
        workdir=env.workdir,
        install_commands=[*env.install_commands, *(extra_install or [])],
        bundle=uses_bundle(profile),
    )


def uses_bundle(profile: Profile) -> bool:
    """Local (file://) repositories are shipped into the build context as a git bundle."""
    return profile.repo_url.startswith("file://")


def make_bundle(repo: Path, dest: Path) -> Path:
    """Write a git bundle of every ref in `repo` to `dest`."""
    subprocess.run(
        ["git", "bundle", "create", "-q", str(dest), "--all"],
        cwd=repo,
        check=True,
        capture_output=True,
    )
    return dest


def image_tag(profile: Profile, dockerfile: str) -> str:
    """Content-addressed image tag: the same recipe always gets the same tag."""
    return f"taskforge-env/{profile.name}:{sha256_text(dockerfile)[:16]}"


class ImageBuildError(RuntimeError):
    """`docker build` of an environment image failed."""


def build_image(
    dockerfile: str,
    tag: str,
    extra_ca_file: str | None = None,
    timeout_sec: int = 1800,
    bundle_repo: Path | None = None,
) -> None:
    """Build `dockerfile` as `tag`. An extra CA file is dropped into the context if given."""
    ctx = Path(tempfile.mkdtemp(prefix="tfbuild-"))
    try:
        (ctx / "Dockerfile").write_text(dockerfile, encoding="utf-8")
        if bundle_repo is not None:
            make_bundle(bundle_repo, ctx / "repo.bundle")
        if extra_ca_file:
            shutil.copyfile(extra_ca_file, ctx / "extra-ca.crt")
        proc = subprocess.run(
            ["docker", "build", "-q", "-t", tag, str(ctx)],
            capture_output=True,
            text=True,
            timeout=timeout_sec,
            check=False,
        )
        if proc.returncode != 0:
            raise ImageBuildError(f"docker build of {tag} failed:\n{proc.stderr[-4000:]}")
    finally:
        shutil.rmtree(ctx, ignore_errors=True)
