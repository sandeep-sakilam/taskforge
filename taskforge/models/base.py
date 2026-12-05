"""Backend interface and request/response types."""

from __future__ import annotations

from typing import Any, Protocol

from pydantic import BaseModel, Field

from taskforge.hashing import canonical_json, sha256_text


class ModelError(RuntimeError):
    pass


class ReplayMiss(ModelError):
    """Replay mode needed a model response that was never recorded."""


class BudgetExceeded(ModelError):
    """The run reached TASKFORGE_BUDGET_USD; it stops cleanly instead of calling the model."""


class ModelRequest(BaseModel):
    """A normalised Messages request. Everything except `tags` goes into the cache key."""

    role: str
    model: str
    system: str
    messages: list[dict[str, Any]]
    tools: list[dict[str, Any]] = Field(default_factory=list)
    output_schema: dict[str, Any] | None = None
    max_tokens: int = 16000
    effort: str | None = None
    tags: dict[str, str] = Field(default_factory=dict)

    def key_material(self) -> dict[str, Any]:
        return self.model_dump(exclude={"tags"})

    @property
    def key(self) -> str:
        return sha256_text(canonical_json(self.key_material()))


class Usage(BaseModel):
    input_tokens: int = 0
    output_tokens: int = 0
    cache_read_input_tokens: int = 0
    cache_creation_input_tokens: int = 0


class ModelResponse(BaseModel):
    content: list[dict[str, Any]]
    stop_reason: str | None = None
    model: str
    usage: Usage = Field(default_factory=Usage)
    cost_usd: float = 0.0
    backend: str = ""
    cached: bool = False

    @property
    def text(self) -> str:
        return "".join(b.get("text", "") for b in self.content if b.get("type") == "text")

    @property
    def tool_uses(self) -> list[dict[str, Any]]:
        return [b for b in self.content if b.get("type") == "tool_use"]


class Backend(Protocol):
    name: str
    live: bool

    def complete(self, request: ModelRequest) -> ModelResponse: ...


def describe_validation_error(exc: Exception) -> str:
    """A validation error as text that does not depend on the order of keys in the input.

    Cached responses are stored with sorted keys, so anything derived from the raw input
    (such as pydantic's echo of it) would differ between a live run and its replay."""
    from pydantic import ValidationError

    if not isinstance(exc, ValidationError):
        return str(exc)
    errors = exc.errors(include_url=False, include_input=False, include_context=False)
    lines = [f"{len(errors)} validation error(s) for {exc.title}"]
    for err in errors:
        loc = ".".join(str(part) for part in err["loc"]) or "(root)"
        lines.append(f"- {loc}: {err['msg']}")
    return "\n".join(lines)
