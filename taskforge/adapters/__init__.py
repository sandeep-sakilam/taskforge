"""Language adapters: how to run a repository's tests and name its test ids."""

from __future__ import annotations

from taskforge.adapters.base import TestAdapter
from taskforge.adapters.ctest_adapter import CtestAdapter
from taskforge.adapters.pytest_adapter import PytestAdapter
from taskforge.adapters.vitest_adapter import VitestAdapter
from taskforge.profile import Profile


def get_adapter(profile: Profile) -> TestAdapter:
    if profile.test.adapter == "pytest":
        return PytestAdapter(profile)
    if profile.test.adapter == "vitest":
        return VitestAdapter(profile)
    if profile.test.adapter == "ctest":
        return CtestAdapter(profile)
    raise ValueError(f"no test adapter for {profile.test.adapter!r}")


__all__ = ["CtestAdapter", "TestAdapter", "get_adapter"]
