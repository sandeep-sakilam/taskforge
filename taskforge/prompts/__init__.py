"""Prompt templates, one per model role (Jinja2, rendered deterministically)."""

from __future__ import annotations

from jinja2 import Environment, PackageLoader, StrictUndefined

_ENV = Environment(
    loader=PackageLoader("taskforge", "prompts"),
    undefined=StrictUndefined,
    keep_trailing_newline=True,
    autoescape=False,
    trim_blocks=True,
    lstrip_blocks=True,
)


def render_prompt(name: str, **context: object) -> str:
    """Render `taskforge/prompts/<name>.md.j2`."""
    return _ENV.get_template(f"{name}.md.j2").render(**context)
