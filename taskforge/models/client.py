"""ModelClient: cache, budget and structured output on top of a backend.

Every model call in the pipeline goes through `ModelClient.complete`:
1. the normalised request is hashed; a recorded response is returned if present;
2. otherwise the budget is checked (a live call never starts once the budget is reached);
3. the backend is called, the response recorded in `cache/llm/` and its cost tracked.
In `replay` mode the backend is `ReplayBackend`, so a miss fails loudly.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, TypeVar

from pydantic import BaseModel, ValidationError

from taskforge.config import Settings
from taskforge.models.base import (
    Backend,
    ModelError,
    ModelRequest,
    ModelResponse,
    describe_validation_error,
)
from taskforge.models.cache import LLMCache
from taskforge.models.cost import CostTracker

T = TypeVar("T", bound=BaseModel)

# Role -> (model, effort). The strongest model writes specs, code and tests; a cheaper one
# filters, judges duplicates and reviews.
DEFAULT_ROLES: dict[str, tuple[str, str]] = {
    "ideation": ("claude-opus-5-5", "high"),
    "spec_writer": ("claude-opus-5-5", "high"),
    "implementer": ("claude-opus-5-5", "high"),
    "test_writer": ("claude-opus-5-5", "high"),
    "reviewer": ("claude-opus-5-5", "medium"),
    "decoy_writer": ("claude-sonnet-5-5", "medium"),
    "duplicate_judge": ("claude-sonnet-5-5", "low"),
    "filter": ("claude-sonnet-5-5", "low"),
    "independent_solver": ("claude-sonnet-5-5", "medium"),
    "triage": ("claude-sonnet-5-5", "low"),
}


def strict_schema(model: type[BaseModel]) -> dict[str, Any]:
    """JSON schema for structured output: closed objects, every property required, and
    validation keywords the output format does not need stripped (pydantic re-validates)."""
    schema = model.model_json_schema()
    drop = {
        "default",
        "minLength",
        "maxLength",
        "pattern",
        "minimum",
        "maximum",
        "exclusiveMinimum",
        "exclusiveMaximum",
        "minItems",
        "maxItems",
        "uniqueItems",
        "examples",
    }

    def walk(node: Any) -> Any:
        if isinstance(node, dict):
            out = {k: walk(v) for k, v in node.items() if k not in drop}
            if out.get("type") == "object" and "properties" in out:
                out["additionalProperties"] = False
                out["required"] = list(out["properties"].keys())
            return out
        if isinstance(node, list):
            return [walk(v) for v in node]
        return node

    result = walk(schema)
    assert isinstance(result, dict)
    return result


@dataclass
class ModelClient:
    backend: Backend
    cache: LLMCache
    tracker: CostTracker
    roles: dict[str, tuple[str, str]] = field(default_factory=lambda: dict(DEFAULT_ROLES))
    max_structured_attempts: int = 3

    def model_for(self, role: str) -> tuple[str, str]:
        return self.roles.get(role, ("claude-opus-5-5", "medium"))

    def request(
        self,
        role: str,
        system: str,
        messages: list[dict[str, Any]],
        *,
        tools: list[dict[str, Any]] | None = None,
        output_schema: dict[str, Any] | None = None,
        max_tokens: int = 32000,
        tags: dict[str, str] | None = None,
    ) -> ModelRequest:
        model, effort = self.model_for(role)
        return ModelRequest(
            role=role,
            model=model,
            system=system,
            messages=messages,
            tools=tools or [],
            output_schema=output_schema,
            max_tokens=max_tokens,
            effort=effort,
            tags=tags or {},
        )

    def complete(self, request: ModelRequest) -> ModelResponse:
        cached = self.cache.get(request)
        if cached is not None:
            self.tracker.record(
                request.role, request.model, cached.usage, cached.cost_usd, True, request.tags
            )
            return cached.model_copy(update={"cached": True})
        if self.backend.live:
            self.tracker.check()
        response = self.backend.complete(request)
        if response.stop_reason == "refusal":
            raise ModelError(f"the model declined the {request.role} request")
        self.cache.put(request, response)
        self.tracker.record(
            request.role, request.model, response.usage, response.cost_usd, False, request.tags
        )
        return response

    def structured(
        self,
        role: str,
        system: str,
        prompt: str,
        schema: type[T],
        *,
        tags: dict[str, str] | None = None,
        max_tokens: int = 32000,
    ) -> T:
        """Ask for JSON matching `schema`; on invalid output retry with the error as feedback."""
        messages: list[dict[str, Any]] = [{"role": "user", "content": prompt}]
        json_schema = strict_schema(schema)
        last_error = ""
        for _attempt in range(self.max_structured_attempts):
            req = self.request(
                role,
                system,
                messages,
                output_schema=json_schema,
                max_tokens=max_tokens,
                tags=tags,
            )
            response = self.complete(req)
            text = response.text.strip()
            try:
                return schema.model_validate(json.loads(text))
            except (json.JSONDecodeError, ValidationError) as exc:
                last_error = describe_validation_error(exc)[:2000]
                messages = [
                    *messages,
                    {"role": "assistant", "content": [{"type": "text", "text": text or "{}"}]},
                    {
                        "role": "user",
                        "content": "That output did not validate against the schema:\n"
                        f"{last_error}\nReply again with corrected JSON only.",
                    },
                ]
        raise ModelError(f"{role}: no valid structured output after retries: {last_error}")


def make_backend(settings: Settings) -> Backend:
    if settings.backend == "anthropic":
        from taskforge.models.anthropic_backend import AnthropicBackend

        return AnthropicBackend(settings.api_key or "", settings.base_url)
    if settings.backend == "cli":
        from taskforge.models.cli_agent import CliAgentBackend

        return CliAgentBackend()
    if settings.backend == "mock":
        from taskforge.models.mock import MockBackend

        return MockBackend()
    from taskforge.models.replay import ReplayBackend

    return ReplayBackend()


def make_client(
    settings: Settings, ledger_path: Path | None = None, backend: Backend | None = None
) -> ModelClient:
    return ModelClient(
        backend=backend or make_backend(settings),
        cache=LLMCache(settings.cache_dir),
        tracker=CostTracker(
            settings.budget_usd,
            ledger_path,
            other_ledgers=sorted(
                [
                    *(settings.root / "runs").glob("*/cost.json"),
                    *(settings.root / "runs").glob("*/calibration/cost.json"),
                ]
            ),
        ),
    )
