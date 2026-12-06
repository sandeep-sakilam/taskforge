"""Language support: everything the pipeline needs to know about a repository's language.

The profile names the language; `language_for(profile)` returns its implementation. The
pipeline asks the language (never a hard-coded rule) how to parse test files and their
requirement tags, which public names tests use, how to mutate source lines, how to check a
file's syntax, how to lint, what a tamper attempt looks like and how to word the prompts.
Adding a repository in a new language means adding a profile and, here, one module.
"""

from __future__ import annotations

from taskforge.languages.base import Language
from taskforge.profile import Profile


def language_for(profile: Profile) -> Language:
    if profile.language == "python":
        from taskforge.languages.python import PythonLanguage

        return PythonLanguage()
    if profile.language == "typescript":
        from taskforge.languages.typescript import TypeScriptLanguage

        return TypeScriptLanguage()
    if profile.language == "cpp":
        from taskforge.languages.cpp import CppLanguage

        return CppLanguage()
    raise ValueError(f"no language support for {profile.language!r}")


__all__ = ["Language", "language_for"]
