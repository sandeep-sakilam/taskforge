"""Content-addressed record/replay cache for model calls: cache/llm/<sha256>.json.gz
(deterministic gzip of the request and response; plain `.json` entries are still read)."""

from __future__ import annotations

import gzip
import json
from pathlib import Path
from typing import Any

from taskforge.hashing import read_json
from taskforge.models.base import ModelRequest, ModelResponse


class LLMCache:
    def __init__(self, cache_dir: Path) -> None:
        self.dir = cache_dir / "llm"
        self.used_keys: set[str] = set()

    def path(self, key: str) -> Path:
        return self.dir / f"{key}.json.gz"

    def load(self, key: str) -> dict[str, Any] | None:
        gz = self.path(key)
        if gz.is_file():
            value = json.loads(gzip.decompress(gz.read_bytes()).decode("utf-8"))
            assert isinstance(value, dict)
            return value
        plain = self.dir / f"{key}.json"
        if plain.is_file():
            data = read_json(plain)
            assert isinstance(data, dict)
            return data
        return None

    def get(self, request: ModelRequest) -> ModelResponse | None:
        key = request.key
        self.used_keys.add(key)
        data = self.load(key)
        if data is None:
            return None
        return ModelResponse.model_validate(data["response"])

    def put(self, request: ModelRequest, response: ModelResponse) -> None:
        stored = response.model_copy(update={"cached": False})
        write_entry(
            self.path(request.key),
            {
                "key": request.key,
                "request": request.key_material(),
                "response": stored.model_dump(),
            },
        )


def write_entry(path: Path, value: dict[str, Any]) -> None:
    """Deterministic gzip JSON (no timestamp in the gzip header)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    raw = json.dumps(value, sort_keys=True, indent=1, ensure_ascii=False).encode("utf-8")
    path.write_bytes(gzip.compress(raw, mtime=0))


def compact(cache_dir: Path) -> int:
    """Convert plain `.json` entries to `.json.gz` (same content); return how many."""
    count = 0
    for plain in sorted((cache_dir / "llm").glob("*.json")):
        data = read_json(plain)
        write_entry(plain.with_suffix(".json.gz"), data)
        plain.unlink()
        count += 1
    return count
