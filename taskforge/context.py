"""Run context: profile, settings, executor and the run folder layout."""

from __future__ import annotations

from dataclasses import dataclass
from functools import cached_property
from pathlib import Path

from taskforge.config import Settings
from taskforge.environment import build_image, image_tag, render_dockerfile, uses_bundle
from taskforge.execution import Executor, ImageRegistry
from taskforge.languages import Language, language_for
from taskforge.models import ModelClient, make_client
from taskforge.profile import Profile, load_profile, profile_hash


@dataclass
class RunContext:
    profile: Profile
    profile_path: Path
    run_id: str
    settings: Settings
    executor: Executor
    # Replay only: folder holding committed task folders whose evidence/ has the recorded
    # Harbor gate results (G2-G4), read instead of running Harbor.
    recorded_evidence: Path | None = None
    # Replay only: the committed run folder, whose tasks/<id>/harbor.json holds the Harbor
    # results of tasks that were never published (rejected ones).
    recorded_run: Path | None = None

    @classmethod
    def create(
        cls, profile_path: Path, run_id: str, settings: Settings, exec_mode: str | None = None
    ) -> RunContext:
        profile = load_profile(profile_path)
        executor = Executor(
            settings.cache_dir,
            mode=exec_mode or settings.exec_mode,
            images=ImageRegistry(),
            tmp_root=settings.work_dir / "tmp",
        )
        ctx = cls(profile, profile_path, run_id, settings, executor)
        ctx.register_image(ctx.env_dockerfile)
        return ctx

    @property
    def root(self) -> Path:
        return self.settings.root

    @property
    def run_dir(self) -> Path:
        return self.root / "runs" / self.run_id

    def stage_dir(self, stage: str) -> Path:
        path = self.run_dir / stage
        path.mkdir(parents=True, exist_ok=True)
        return path

    @property
    def repo_dir(self) -> Path:
        return self.settings.work_dir / "repos" / self.profile.name

    @cached_property
    def models(self) -> ModelClient:
        return make_client(self.settings, ledger_path=self.run_dir / "cost.json")

    @cached_property
    def language(self) -> Language:
        return language_for(self.profile)

    @cached_property
    def env_dockerfile(self) -> str:
        return render_dockerfile(self.profile)

    @property
    def env_image(self) -> str:
        return image_tag(self.profile, self.env_dockerfile)

    @cached_property
    def profile_hash(self) -> str:
        return profile_hash(self.profile_path)

    def register_image(self, dockerfile: str) -> str:
        tag = image_tag(self.profile, dockerfile)
        extra_ca = self.settings.extra_ca_file
        bundle_repo = self.repo_dir if uses_bundle(self.profile) else None

        def _build() -> None:
            if bundle_repo is not None:
                from taskforge.repo import ensure_clone

                ensure_clone(self.profile.repo_url, bundle_repo, self.profile.base_commit)
            build_image(dockerfile, tag, extra_ca_file=extra_ca, bundle_repo=bundle_repo)

        self.executor.images.register(tag, _build)
        return tag
