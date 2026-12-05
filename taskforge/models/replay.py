"""Replay backend: recorded responses only, no network. A miss is an error."""

from __future__ import annotations

from taskforge.models.base import ModelRequest, ModelResponse, ReplayMiss


class ReplayBackend:
    name = "replay"
    live = False

    def complete(self, request: ModelRequest) -> ModelResponse:
        raise ReplayMiss(
            f"replay mode: no recorded model response for role {request.role!r} "
            f"(key {request.key[:16]}); this request was never recorded. Re-run with a live "
            "backend (TASKFORGE_MODEL_BACKEND=anthropic) to record it."
        )
