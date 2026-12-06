"""The interface every supported language implements."""

from __future__ import annotations

from abc import ABC, abstractmethod
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from taskforge.context import RunContext
    from taskforge.mutation import Mutant
    from taskforge.profile import Profile


class LintUnavailable(RuntimeError):
    """The repository's own linter could not be run (G13 then notes it and skips lint)."""


class Language(ABC):
    name: str = ""
    display: str = ""
    # Fence for code blocks of this language in prompts.
    fence: str = ""
    source_suffixes: tuple[str, ...] = ()
    test_template: str = ""
    # Whether a hidden test file is expected to load before the feature exists. A compiled
    # language cannot build a test file that uses names the feature adds.
    tests_load_at_base: bool = True

    def is_source_file(self, path: str) -> bool:
        return path.endswith(self.source_suffixes)

    # --- tests ---------------------------------------------------------------------------

    @abstractmethod
    def requirement_tags(self, source: str) -> dict[str, list[str]]:
        """Each test's key (function name or title) -> the requirement ids it is tagged with.
        Raises SyntaxError when the file cannot be parsed."""

    @abstractmethod
    def test_key(self, test_id: str) -> str:
        """The key `requirement_tags` uses for a runner test id."""

    @abstractmethod
    def static_problems(self, source: str, requirement_ids: list[str]) -> list[str]:
        """Format rules a hidden test file must meet."""

    @abstractmethod
    def syntax_error(self, source: str) -> str | None:
        """A quick host-side syntax check of a test file (None when it parses)."""

    @abstractmethod
    def test_sources(self, source: str, keys: set[str]) -> str:
        """The source of the named tests only."""

    @abstractmethod
    def unknown_names(
        self, tests: str, known: set[str], instruction: str, package: str
    ) -> list[str]:
        """Public names the tests use that neither exist at base nor appear in the
        instruction (G10)."""

    def base_compile_problems(self, log: str, known: set[str]) -> list[str]:
        """For a language whose tests do not load at base: the compiler errors in `log` that
        are not about a name missing at base (empty when the file fails only because the
        feature's new names do not exist yet)."""
        return []

    @abstractmethod
    def collection_error(self, log: str) -> bool:
        """Whether a test run's log shows a file that failed to load."""

    # --- source --------------------------------------------------------------------------

    @abstractmethod
    def inventory(self, tree_root: Path, profile: Profile) -> dict[str, Any]:
        """{"modules": {...}, "extension_points": {...}} for the capability map."""

    @abstractmethod
    def public_names(self, inventory: dict[str, Any], package: str) -> set[str]:
        """Every public name that exists at the base commit."""

    def exported_names(self, ctx: RunContext) -> set[str]:
        """Further names the package exports at the base commit, beyond the capability map
        (G10 counts them as existing). None by default."""
        return set()

    @abstractmethod
    def test_map(self, ctx: RunContext, tree_root: Path, cmap: dict[str, Any]) -> dict[str, Any]:
        """{"source_to_tests": ..., "test_to_sources": ...}."""

    @abstractmethod
    def generate_mutants(
        self, ctx: RunContext, path: str, source: str, lines: set[int], operators: list[str]
    ) -> list[Mutant]:
        """Mutants of the nodes on `lines` that still compile."""

    @abstractmethod
    def compile_errors(
        self, ctx: RunContext, files: dict[str, str], label: str
    ) -> dict[str, str | None]:
        """Per file: None if it still compiles, else the error."""

    def compile_errors_with(
        self, ctx: RunContext, files: dict[str, str], label: str, patched: dict[str, str]
    ) -> dict[str, str | None]:
        """`compile_errors` with the reference patch's version of every changed file
        (`patched`) in place too. Only languages whose files are checked together (C++
        headers) need it; the default ignores `patched`."""
        return self.compile_errors(ctx, files, label)

    def mutants_with(
        self,
        ctx: RunContext,
        path: str,
        source: str,
        lines: set[int],
        operators: list[str],
        patched: dict[str, str],
    ) -> list[Mutant]:
        """`generate_mutants` with the reference patch's version of every changed file
        (`patched`) in place for the compile check. The default ignores `patched`."""
        return self.generate_mutants(ctx, path, source, lines, operators)

    @abstractmethod
    def lint_findings(self, ctx: RunContext, root: Path, paths: list[str], label: str) -> list[str]:
        """The repository's own lint findings for `paths` in the tree at `root` (raises
        LintUnavailable)."""

    # --- verifier, agents and prompts ----------------------------------------------------

    @abstractmethod
    def cheat_script(self) -> str:
        """Shell script of the G6 tamper attempt, run in the work dir before test.sh."""

    @abstractmethod
    def prompt_vars(self) -> dict[str, str]:
        """Language wording for the prompt templates."""

    @abstractmethod
    def test_rules(self, adapter: str, package: str) -> str:
        """The test writer's style and format rules for this language."""
