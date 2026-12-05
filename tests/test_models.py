import json
from pathlib import Path
from typing import Any

import pytest
from pydantic import BaseModel

from taskforge.models.anthropic_backend import AnthropicBackend
from taskforge.models.base import BudgetExceeded, ModelRequest, ModelResponse, ReplayMiss, Usage
from taskforge.models.cache import LLMCache
from taskforge.models.client import ModelClient, strict_schema
from taskforge.models.cost import CostTracker, cost_of
from taskforge.models.mock import MockBackend
from taskforge.models.replay import ReplayBackend

ROOT = Path(__file__).resolve().parent.parent


class Card(BaseModel):
    title: str
    tags: list[str]
    note: str | None = None


class LiveFake:
    """A 'live' backend that records whether it was called."""

    name = "fake"
    live = True

    def __init__(self) -> None:
        self.calls = 0

    def complete(self, request: ModelRequest) -> ModelResponse:
        self.calls += 1
        return ModelResponse(
            content=[{"type": "text", "text": '{"title": "t", "tags": [], "note": null}'}],
            stop_reason="end_turn",
            model=request.model,
            usage=Usage(input_tokens=1000, output_tokens=100),
            cost_usd=0.5,
        )


def _client(
    tmp: Path, backend: Any, budget: float = 10.0, ledger: str = "cost.json"
) -> ModelClient:
    return ModelClient(backend, LLMCache(tmp), CostTracker(budget, tmp / ledger))


def test_request_key_ignores_tags() -> None:
    a = ModelRequest(role="r", model="m", system="s", messages=[], tags={"task": "1"})
    b = ModelRequest(role="r", model="m", system="s", messages=[], tags={"task": "2"})
    c = ModelRequest(role="r", model="m", system="s2", messages=[])
    assert a.key == b.key != c.key


def test_replay_miss_fails_loudly(tmp_path: Path) -> None:
    client = _client(tmp_path, ReplayBackend())
    with pytest.raises(ReplayMiss, match="never recorded"):
        client.complete(client.request("spec_writer", "s", [{"role": "user", "content": "x"}]))


def test_zero_budget_stops_before_first_call(tmp_path: Path) -> None:
    fake = LiveFake()
    client = _client(tmp_path, fake, budget=0.0)
    with pytest.raises(BudgetExceeded):
        client.complete(client.request("ideation", "s", [{"role": "user", "content": "x"}]))
    assert fake.calls == 0


def test_budget_stops_once_reached(tmp_path: Path) -> None:
    fake = LiveFake()
    client = _client(tmp_path, fake, budget=0.9)
    client.complete(client.request("ideation", "s", [{"role": "user", "content": "a"}]))
    client.complete(client.request("ideation", "s", [{"role": "user", "content": "b"}]))
    with pytest.raises(BudgetExceeded):
        client.complete(client.request("ideation", "s", [{"role": "user", "content": "c"}]))
    assert fake.calls == 2
    # the ledger persists, so a resumed run keeps counting earlier spend
    resumed = _client(tmp_path, LiveFake(), budget=0.9)
    with pytest.raises(BudgetExceeded):
        resumed.complete(resumed.request("ideation", "s", [{"role": "user", "content": "d"}]))


def test_record_then_replay(tmp_path: Path) -> None:
    live = _client(tmp_path, LiveFake())
    req = live.request("filter", "s", [{"role": "user", "content": "x"}])
    first = live.complete(req)
    assert (tmp_path / "llm" / f"{req.key}.json.gz").is_file()
    replay = _client(tmp_path, ReplayBackend(), ledger="replay-cost.json")
    again = replay.complete(req)
    assert again.cached and again.content == first.content
    assert replay.tracker.summary()["live_usd"] == 0
    assert replay.tracker.summary()["recorded_usd"] == 0.5


def test_cached_request_skips_budget_check(tmp_path: Path) -> None:
    live = _client(tmp_path, LiveFake())
    req = live.request("filter", "s", [{"role": "user", "content": "x"}])
    live.complete(req)
    broke = _client(tmp_path, LiveFake(), budget=0.0)
    assert broke.complete(req).cached


def test_structured_retries_on_invalid_output(tmp_path: Path) -> None:
    answers = iter(["not json", {"title": 1}, {"title": "ok", "tags": ["a"], "note": None}])
    mock = MockBackend(lambda req: next(answers))
    client = _client(tmp_path, mock)
    card = client.structured("spec_writer", "sys", "make a card", Card)
    assert card.title == "ok"
    assert len(mock.calls) == 3
    assert "did not validate" in json.dumps(mock.calls[-1].messages[-1])


def test_strict_schema_closes_objects() -> None:
    schema = strict_schema(Card)
    assert schema["additionalProperties"] is False
    assert schema["required"] == ["title", "tags", "note"]
    assert "default" not in json.dumps(schema)


def test_cost_of_known_model() -> None:
    usage = Usage(input_tokens=1_000_000, output_tokens=1_000_000)
    assert cost_of("claude-opus-5-5", usage) == 24.0
    assert cost_of("claude-sonnet-5-5", usage) == 12.0


def test_anthropic_params_have_no_sampling_or_forced_tools() -> None:
    backend = AnthropicBackend.__new__(AnthropicBackend)
    req = ModelRequest(
        role="r",
        model="claude-opus-5-5",
        system="s",
        messages=[{"role": "user", "content": "x"}],
        tools=[{"name": "t", "description": "d", "input_schema": {"type": "object"}}],
        output_schema={"type": "object"},
        effort="high",
    )
    params = backend.build_params(req)
    assert "temperature" not in params and "top_p" not in params
    assert params["tool_choice"] == {"type": "auto"}
    assert params["output_config"]["effort"] == "high"
    assert params["output_config"]["format"]["type"] == "json_schema"


def test_pipeline_never_touches_anthropic_api_key() -> None:
    for path in (ROOT / "taskforge").rglob("*.py"):
        assert "ANTHROPIC_API_KEY" not in path.read_text(), path


def test_ledger_keeps_entries_and_budget_spans_runs(tmp_path: Path) -> None:
    from taskforge.models.base import BudgetExceeded, Usage

    a, b = tmp_path / "a" / "cost.json", tmp_path / "b" / "cost.json"
    first = CostTracker(10.0, a)
    first.record("ideation", "m", Usage(input_tokens=1), 4.0, False, {})
    second = CostTracker(10.0, a)
    second.record("spec_writer", "m", Usage(input_tokens=1), 1.0, False, {})
    assert second.summary()["by_role"] == {"ideation": 4.0, "spec_writer": 1.0}
    assert second.live_usd == 5.0
    other = CostTracker(10.0, b, other_ledgers=[a, b])
    other.record("reviewer", "m", Usage(input_tokens=1), 4.0, False, {})
    other.check()  # 9.0 of 10.0
    other.record("reviewer", "m", Usage(input_tokens=1), 1.0, False, {})
    with pytest.raises(BudgetExceeded):
        other.check()


def test_cache_reads_plain_entries_and_compacts(tmp_path: Path) -> None:
    from taskforge.hashing import write_json
    from taskforge.models.cache import compact

    cache = LLMCache(tmp_path)
    req = ModelRequest(role="r", model="m", system="s", messages=[{"role": "user", "content": "x"}])
    resp = ModelResponse(
        content=[{"type": "text", "text": "hi"}], model="m", stop_reason="end_turn"
    )
    write_json(
        tmp_path / "llm" / f"{req.key}.json",
        {"key": req.key, "request": {}, "response": resp.model_dump()},
    )
    assert cache.get(req) is not None and cache.get(req).text == "hi"
    assert compact(tmp_path) == 1
    gz = tmp_path / "llm" / f"{req.key}.json.gz"
    first = gz.read_bytes()
    assert cache.get(req).text == "hi"
    cache.put(req, resp)
    assert gz.read_bytes() != b"" and not (tmp_path / "llm" / f"{req.key}.json").exists()
    assert first[:4] == gz.read_bytes()[:4]


def test_validation_message_ignores_key_order() -> None:
    from pydantic import ValidationError

    from taskforge.models.base import describe_validation_error

    class M(BaseModel):
        a: int
        b: str
        c: list[str]

    msgs = []
    for data in ({"a": "x", "b": "y"}, {"b": "y", "a": "x"}):
        try:
            M.model_validate(data)
        except ValidationError as exc:
            msgs.append(describe_validation_error(exc))
    assert msgs[0] == msgs[1]
    assert "- a: " in msgs[0] and "- c: Field required" in msgs[0] and "input" not in msgs[0]
