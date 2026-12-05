"""Content-addressed record/replay cache for model calls: cache/llm/<sha256>.json."""

from __future__ import annotations

from pathlib import Path

from taskforge.hashing import read_json, write_json
from taskforge.models.base import ModelRequest, ModelResponse


class LLMCache:
    def __init__(self, cache_dir: Path) -> None:
        self.dir = cache_dir / "llm"
        self.used_keys: set[str] = set()

    def path(self, key: str) -> Path:
        return self.dir / f"{key}.json"

    def get(self, request: ModelRequest) -> ModelResponse | None:
        key = request.key
        self.used_keys.add(key)
        path = self.path(key)
        if not path.is_file():
            return None
        data = read_json(path)
        return ModelResponse.model_validate(data["response"])

    def put(self, request: ModelRequest, response: ModelResponse) -> None:
        stored = response.model_copy(update={"cached": False})
        write_json(
            self.path(request.key),
            {
                "key": request.key,
                "request": request.key_material(),
                "response": stored.model_dump(),
            },
        )
