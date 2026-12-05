"""Anthropic Messages API backend.

The SDK client is given `TASKFORGE_LLM_API_KEY` and the base URL explicitly; this code never
reads or sets the SDK's default key variable. Requests stream (long outputs never hit HTTP timeouts),
use adaptive thinking (always on for the current Opus/Sonnet models; depth is set with
`output_config.effort`), automatic prompt caching, and `output_config.format` for structured
output. Sampling parameters and forced tool choice are not sent: current models reject them.
"""

from __future__ import annotations

from typing import Any

from taskforge.models.base import ModelError, ModelRequest, ModelResponse, Usage
from taskforge.models.cost import cost_of


class AnthropicBackend:
    name = "anthropic"
    live = True

    def __init__(self, api_key: str, base_url: str, timeout_sec: float = 900.0) -> None:
        import anthropic

        if not api_key:
            raise ModelError("the anthropic backend needs TASKFORGE_LLM_API_KEY")
        self._client = anthropic.Anthropic(
            api_key=api_key, base_url=base_url, max_retries=4, timeout=timeout_sec
        )

    def build_params(self, request: ModelRequest) -> dict[str, Any]:
        params: dict[str, Any] = {
            "model": request.model,
            "max_tokens": request.max_tokens,
            "system": request.system,
            "messages": request.messages,
            "cache_control": {"type": "ephemeral"},
        }
        output_config: dict[str, Any] = {}
        if request.effort:
            output_config["effort"] = request.effort
        if request.output_schema is not None:
            output_config["format"] = {"type": "json_schema", "schema": request.output_schema}
        if output_config:
            params["output_config"] = output_config
        if request.tools:
            params["tools"] = request.tools
            params["tool_choice"] = {"type": "auto"}
        return params

    def complete(self, request: ModelRequest) -> ModelResponse:
        import anthropic

        try:
            with self._client.messages.stream(**self.build_params(request)) as stream:
                message = stream.get_final_message()
        except anthropic.APIStatusError as exc:
            raise ModelError(f"model API error {exc.status_code}: {exc.message}") from exc
        except anthropic.APIConnectionError as exc:
            raise ModelError(f"model API connection error: {exc}") from exc
        usage = Usage(
            input_tokens=message.usage.input_tokens or 0,
            output_tokens=message.usage.output_tokens or 0,
            cache_read_input_tokens=message.usage.cache_read_input_tokens or 0,
            cache_creation_input_tokens=message.usage.cache_creation_input_tokens or 0,
        )
        content = [block.model_dump(mode="json", exclude_none=True) for block in message.content]
        return ModelResponse(
            content=content,
            stop_reason=message.stop_reason,
            model=message.model,
            usage=usage,
            cost_usd=cost_of(request.model, usage),
            backend=self.name,
        )
