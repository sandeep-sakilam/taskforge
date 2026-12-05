"""Agent CLI backend: a headless coding-agent CLI already logged in on this machine.

Runs `<cli> -p --output-format json` as a subprocess with the prompt on stdin. Only plain
text and structured (JSON-in-text) requests are supported; tool-using agent loops need the
API backend. Used only when the CLI is installed and authenticated.
"""

from __future__ import annotations

import json
import shutil
import subprocess

from taskforge.models.base import ModelError, ModelRequest, ModelResponse, Usage


class CliAgentBackend:
    name = "cli"
    live = True

    def __init__(self, command: str = "claude", timeout_sec: int = 1800) -> None:
        if shutil.which(command) is None:
            raise ModelError(f"agent CLI {command!r} is not installed")
        self.command = command
        self.timeout_sec = timeout_sec

    def _prompt(self, request: ModelRequest) -> str:
        parts = [request.system, ""]
        for message in request.messages:
            content = message["content"]
            if isinstance(content, str):
                parts.append(content)
            else:
                parts.extend(b.get("text", "") for b in content if b.get("type") == "text")
        if request.output_schema is not None:
            parts.append(
                "Reply with only a JSON object matching this JSON schema, no prose:\n"
                + json.dumps(request.output_schema)
            )
        return "\n\n".join(parts)

    def complete(self, request: ModelRequest) -> ModelResponse:
        if request.tools:
            raise ModelError("the agent CLI backend does not support tool-using requests")
        proc = subprocess.run(
            [self.command, "-p", "--output-format", "json", "--model", request.model],
            input=self._prompt(request),
            capture_output=True,
            text=True,
            timeout=self.timeout_sec,
            check=False,
        )
        if proc.returncode != 0:
            raise ModelError(f"agent CLI failed: {proc.stderr[-2000:]}")
        data = json.loads(proc.stdout)
        text = str(data.get("result", ""))
        if request.output_schema is not None:
            start, end = text.find("{"), text.rfind("}")
            if start >= 0 and end > start:
                text = text[start : end + 1]
        usage_raw = data.get("usage") or {}
        usage = Usage(
            input_tokens=int(usage_raw.get("input_tokens", 0)),
            output_tokens=int(usage_raw.get("output_tokens", 0)),
        )
        return ModelResponse(
            content=[{"type": "text", "text": text}],
            stop_reason="end_turn",
            model=request.model,
            usage=usage,
            cost_usd=float(data.get("total_cost_usd", 0.0)),
            backend=self.name,
        )
