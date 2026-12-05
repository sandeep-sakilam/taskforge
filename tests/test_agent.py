from pathlib import Path
from typing import Any

import pytest
from pydantic import BaseModel

from taskforge.agent import TreeTools, run_agent
from taskforge.models.base import ModelError, ModelRequest
from taskforge.models.cache import LLMCache
from taskforge.models.client import ModelClient
from taskforge.models.cost import CostTracker
from taskforge.models.mock import MockBackend


class Answer(BaseModel):
    summary: str


def _tool_use(i: int, name: str, args: dict[str, Any]) -> dict[str, Any]:
    return {"type": "tool_use", "id": f"t{i}", "name": name, "input": args}


def _client(tmp: Path, script: list[Any]) -> tuple[ModelClient, MockBackend]:
    it = iter(script)
    mock = MockBackend(lambda req: next(it))
    return ModelClient(mock, LLMCache(tmp / "c"), CostTracker(10, None)), mock


def test_agent_reads_then_submits(tmp_path: Path) -> None:
    (tmp_path / "repo").mkdir()
    (tmp_path / "repo" / "a.txt").write_text("hello\nworld\n")
    client, mock = _client(
        tmp_path,
        [
            [_tool_use(1, "read_file", {"path": "a.txt"})],
            [_tool_use(2, "submit", {"summary": 3})],  # invalid, gets an error back
            [_tool_use(3, "submit", {"summary": "two lines"})],
        ],
    )
    res = run_agent(client, "r", "sys", "task", TreeTools(tmp_path / "repo").tools(), Answer)
    assert res.result == Answer(summary="two lines")
    assert res.turns == 3
    second: ModelRequest = mock.calls[1]
    assert "hello" in str(second.messages[-1]["content"][0]["content"])
    third = mock.calls[2]
    assert third.messages[-1]["content"][0]["is_error"] is True


def test_agent_gives_up_after_max_turns(tmp_path: Path) -> None:
    client, _ = _client(tmp_path, ["thinking..."] * 3)
    with pytest.raises(ModelError, match="no valid submission"):
        run_agent(client, "r", "s", "t", [], Answer, max_turns=3)


def test_tree_tools_confined_and_guarded(tmp_path: Path) -> None:
    root = tmp_path / "repo"
    (root / "src").mkdir(parents=True)
    (root / "src" / "m.py").write_text("x = 1\n")
    tools = TreeTools(
        root, writable=True, write_guard=lambda p: "no" if p.startswith("tests/") else None
    )
    from taskforge.agent import ToolError

    with pytest.raises(ToolError):
        tools.read_file({"path": "../outside"})
    with pytest.raises(ToolError):
        tools.write_file({"path": "tests/test_x.py", "content": ""})
    tools.replace_in_file({"path": "src/m.py", "old": "x = 1", "new": "x = 2"})
    assert (root / "src" / "m.py").read_text() == "x = 2\n"
    with pytest.raises(ToolError, match="exactly once"):
        tools.replace_in_file({"path": "src/m.py", "old": "nope", "new": ""})
    ro = TreeTools(root)
    with pytest.raises(ToolError, match="read-only"):
        ro.write_file({"path": "src/n.py", "content": ""})


def test_read_file_rejects_bad_line_numbers_as_a_tool_error(tmp_path: Path) -> None:
    from taskforge.agent import ToolError

    (tmp_path / "a.txt").write_text("one\ntwo\n")
    tools = TreeTools(tmp_path)
    assert "two" in tools.read_file({"path": "a.txt", "start_line": 2})
    with pytest.raises(ToolError):
        tools.read_file({"path": "a.txt", "start_line": "1,1"})
