"""Mock backend: canned responses chosen by a scripted responder (tests and e2e runs)."""

from __future__ import annotations

import json
from collections.abc import Callable
from typing import Any

from taskforge.models.base import ModelError, ModelRequest, ModelResponse, Usage

Responder = Callable[[ModelRequest], "list[dict[str, Any]] | dict[str, Any] | str"]


class MockBackend:
    """Returns whatever `responder(request)` gives: a dict (JSON output), a string (text) or
    a list of content blocks (e.g. tool_use blocks for agent loops)."""

    name = "mock"
    live = False

    def __init__(self, responder: Responder | None = None) -> None:
        self.responder = responder
        self.calls: list[ModelRequest] = []

    def complete(self, request: ModelRequest) -> ModelResponse:
        self.calls.append(request)
        if self.responder is None:
            raise ModelError(f"mock backend has no response for role {request.role!r}")
        out = self.responder(request)
        if isinstance(out, list):
            content = out
        elif isinstance(out, dict):
            content = [{"type": "text", "text": json.dumps(out)}]
        else:
            content = [{"type": "text", "text": out}]
        stop = "tool_use" if any(b.get("type") == "tool_use" for b in content) else "end_turn"
        return ModelResponse(
            content=content,
            stop_reason=stop,
            model=request.model,
            usage=Usage(input_tokens=100, output_tokens=50),
            cost_usd=0.0,
            backend=self.name,
        )
