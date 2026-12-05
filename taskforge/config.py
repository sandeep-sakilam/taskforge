"""Settings, backend selection and budget.

Settings come from environment variables (optionally loaded from a `.env` file in the
working directory). Nothing here is needed for `make check`, `make reproduce` or
`make validate`: with no credentials the model backend defaults to `replay`.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

BACKENDS = ("anthropic", "cli", "replay", "mock")
EXEC_MODES = ("live", "replay")


def repo_root() -> Path:
    """Root of the TaskForge checkout (the folder holding `pyproject.toml`)."""
    return Path(__file__).resolve().parent.parent


def load_dotenv(path: Path) -> dict[str, str]:
    """Parse a minimal KEY=VALUE `.env` file. Values already in the environment win."""
    values: dict[str, str] = {}
    if not path.is_file():
        return values
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        values[key.strip()] = value.strip().strip('"').strip("'")
    return values


@dataclass(frozen=True)
class Settings:
    """Resolved runtime settings."""

    backend: str
    api_key: str | None = field(repr=False)
    base_url: str
    budget_usd: float
    exec_mode: str
    extra_ca_file: str | None
    root: Path

    @property
    def cache_dir(self) -> Path:
        return self.root / "cache"

    @property
    def work_dir(self) -> Path:
        return self.root / "work"


def _env(name: str, dotenv: dict[str, str], default: str = "") -> str:
    value = os.environ.get(name)
    if value is None or value == "":
        value = dotenv.get(name, default)
    return value


def load_settings(root: Path | None = None, backend: str | None = None) -> Settings:
    """Resolve settings from the environment and an optional `.env` file."""
    base = root or Path.cwd()
    dotenv = load_dotenv(base / ".env")
    api_key = _env("TASKFORGE_LLM_API_KEY", dotenv) or None
    chosen = backend or _env("TASKFORGE_MODEL_BACKEND", dotenv)
    if not chosen:
        chosen = "anthropic" if api_key else "replay"
    if chosen not in BACKENDS:
        raise ValueError(f"Unknown model backend {chosen!r}; expected one of {BACKENDS}")
    budget_raw = _env("TASKFORGE_BUDGET_USD", dotenv, "30")
    try:
        budget = float(budget_raw)
    except ValueError as exc:
        raise ValueError(f"TASKFORGE_BUDGET_USD must be a number, got {budget_raw!r}") from exc
    exec_mode = _env("TASKFORGE_EXEC_MODE", dotenv, "live")
    if exec_mode not in EXEC_MODES:
        raise ValueError(f"Unknown exec mode {exec_mode!r}; expected one of {EXEC_MODES}")
    return Settings(
        backend=chosen,
        api_key=api_key,
        base_url=_env("TASKFORGE_LLM_BASE_URL", dotenv, "https://api.anthropic.com"),
        budget_usd=budget,
        exec_mode=exec_mode,
        extra_ca_file=_env("TASKFORGE_EXTRA_CA_FILE", dotenv) or None,
        root=base,
    )
