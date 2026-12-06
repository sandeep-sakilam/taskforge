"""Repository profile: everything specific to one repository.

A profile is a YAML file in `profiles/`, validated against `profiles/schema.json` (generated
from the pydantic model below; a unit test keeps the two in step) and then parsed into
`Profile`. The pipeline code reads only the profile, never repository-specific constants.
"""

from __future__ import annotations

import fnmatch
import json
from pathlib import Path
from typing import Literal

import jsonschema
import yaml
from pydantic import BaseModel, ConfigDict, Field

from taskforge.hashing import sha256_text


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class EnvironmentSpec(_Strict):
    base_image: str = Field(description="Docker base image name and tag.")
    base_image_digest: str = Field(pattern=r"^sha256:[0-9a-f]{64}$")
    system_packages: list[str] = Field(default_factory=list)
    workdir: str = "/app"
    install_commands: list[str] = Field(min_length=1)
    snippet_command: str | None = Field(
        default=None,
        description="How the implementer's snippet tool runs a file, with {file} for its path "
        "(run from the work dir). Unset for Python: `python {file}`.",
    )


class CtestSpec(_Strict):
    """How a CMake/ctest repository builds and runs its tests (the ctest adapter): every test
    case of every test executable becomes its own ctest test, so results are per test case."""

    configure_command: str = Field(
        description="Configures a fresh build tree (run by the task's test.sh before building, "
        "so a tampered build tree cannot change what runs)."
    )
    build_command: str = Field(description="Builds the library and test executables.")
    suites: dict[str, str] = Field(
        min_length=1,
        description="Repository test file -> the test executable it is built into (relative "
        "to the work dir). Executables accept --list-tests and --test NAME.",
    )
    feature_compile: str = Field(
        description="Compiles another test file into its own test executable: {file} is the "
        "test file, {bin} the executable to write, {cfg} the folder holding the feature "
        "header and main below."
    )
    feature_header: str = Field(description="Force-included into a feature test file.")
    feature_main: str = Field(description="main() of a feature test executable.")


class TestSpec(_Strict):
    adapter: Literal["pytest", "vitest", "ctest"]
    test_id_format: str
    suite_paths: list[str] = Field(min_length=1)
    feature_test_file: str
    restore_paths: list[str] = Field(min_length=1)
    pytest_ini: str | None = None
    vitest_config: str | None = None
    ctest: CtestSpec | None = None
    baseline_runs: int = Field(default=3, ge=1, le=10)
    timeout_sec: int = Field(default=900, ge=60)


class Family(_Strict):
    id: str = Field(pattern=r"^[a-z0-9-]+$")
    name: str
    description: str


class ChangeKind(_Strict):
    id: str = Field(pattern=r"^[a-z0-9-]+$")
    name: str


class MutationSpec(_Strict):
    adapter: Literal["python-ast", "token"]
    operators: list[str] = Field(min_length=1)
    max_mutants: int = Field(default=40, ge=1)
    min_score: float = Field(default=0.8, ge=0.0, le=1.0)


class Limits(_Strict):
    max_source_lines: int = 400
    min_source_lines: int = 5


class Profile(_Strict):
    name: str = Field(pattern=r"^[a-z0-9-]+$")
    repo_url: str
    base_ref: str
    base_commit: str = Field(pattern=r"^[0-9a-f]{40}$")
    upstream_branch: str = "main"
    license: str
    language: Literal["python", "typescript", "cpp"]
    environment: EnvironmentSpec
    test: TestSpec
    source_globs: list[str] = Field(min_length=1)
    docs_globs: list[str] = Field(default_factory=list)
    changelog_file: str | None = None
    forbidden_paths: list[str] = Field(default_factory=list)
    package_dirs: list[str] = Field(min_length=1)
    public_package: str
    style_notes: str
    feature_families: list[Family] = Field(min_length=5)
    change_kinds: list[ChangeKind] = Field(min_length=4)
    mutation: MutationSpec
    limits: Limits = Field(default_factory=Limits)

    @property
    def family_ids(self) -> list[str]:
        return [f.id for f in self.feature_families]

    @property
    def change_kind_ids(self) -> list[str]:
        return [c.id for c in self.change_kinds]

    @property
    def feature_suffix(self) -> str:
        """Suffix of the feature test file ('.py', '.test.ts'): used for the task's
        tests/test_feature<suffix> and the per-attempt test files."""
        name = self.test.feature_test_file.rsplit("/", 1)[-1]
        if self.language == "python":
            return "." + name.rsplit(".", 1)[-1]
        return name[name.index(".") :] if "." in name else ""

    @property
    def run_targets(self) -> list[str]:
        """What a full run covers: the regression suite paths, plus the feature test file
        when no suite path contains it (jsoncpp's suite is a single file)."""
        targets = list(self.test.suite_paths)
        feature = self.test.feature_test_file
        if not any(feature == p or feature.startswith(p.rstrip("/") + "/") for p in targets):
            targets.append(feature)
        return targets

    @property
    def tasks_dirname(self) -> str:
        return f"{self.name}-{self.base_ref}"

    def classify_path(self, path: str) -> str:
        """Return 'forbidden', 'source', 'docs', 'changelog' or 'other' for a repo path."""
        if any(_glob_match(path, g) for g in self.forbidden_paths):
            return "forbidden"
        if self.changelog_file and path == self.changelog_file:
            return "changelog"
        if any(_glob_match(path, g) for g in self.source_globs):
            return "source"
        if any(_glob_match(path, g) for g in self.docs_globs):
            return "docs"
        return "other"


def _glob_match(path: str, pattern: str) -> bool:
    """fnmatch where `**/` may also match zero directories."""
    if fnmatch.fnmatchcase(path, pattern):
        return True
    return "**/" in pattern and fnmatch.fnmatchcase(path, pattern.replace("**/", ""))


def profile_json_schema() -> dict[str, object]:
    schema = Profile.model_json_schema()
    schema["$schema"] = "https://json-schema.org/draft/2020-12/schema"
    schema["title"] = "TaskForge repository profile"
    return schema


def schema_path() -> Path:
    return Path(__file__).resolve().parent.parent / "profiles" / "schema.json"


class ProfileError(ValueError):
    pass


def load_profile(path: Path) -> Profile:
    """Load, schema-validate and parse a profile YAML file."""
    raw_text = path.read_text(encoding="utf-8")
    data = yaml.safe_load(raw_text)
    schema_file = schema_path()
    schema = (
        json.loads(schema_file.read_text(encoding="utf-8"))
        if schema_file.is_file()
        else profile_json_schema()
    )
    try:
        jsonschema.validate(data, schema)
    except jsonschema.ValidationError as exc:
        where = "/".join(str(p) for p in exc.absolute_path) or "<root>"
        raise ProfileError(f"{path}: {where}: {exc.message}") from exc
    return Profile.model_validate(data)


def profile_hash(path: Path) -> str:
    return sha256_text(path.read_text(encoding="utf-8"))
