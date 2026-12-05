"""Test-runner adapter interface."""

from __future__ import annotations

from abc import ABC, abstractmethod

from taskforge.profile import Profile


class TestAdapter(ABC):
    """Builds the shell commands that run tests and produce a JUnit XML report."""

    scheme: str = ""

    def __init__(self, profile: Profile) -> None:
        self.profile = profile

    @abstractmethod
    def config_files(self) -> dict[str, str]:
        """Fixed runner config files, keyed by file name (placed next to the test script)."""

    @abstractmethod
    def run_command(self, config_dir: str, junit_path: str, targets: list[str]) -> str:
        """Shell command (run from the repository root) that writes `junit_path`."""

    def file_of(self, test_id: str) -> str:
        """The test file a test id belongs to."""
        return test_id.split("::", 1)[0]
