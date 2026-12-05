"""A small tool-using agent loop over the model layer.

The model works through tools we define (read, search, edit, run tests...). The loop ends
when the model calls the `submit` tool with input that validates against the result schema,
or when the turn limit is reached. Every turn goes through `ModelClient.complete`, so the
whole conversation is recorded and replays byte-for-byte as long as tool results are
deterministic (file tools on a fixed tree; container runs through the exec cache).
"""

from __future__ import annotations

import json
import re
import subprocess
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Generic, TypeVar

from pydantic import BaseModel, ValidationError

from taskforge.models.base import ModelError, describe_validation_error
from taskforge.models.client import ModelClient, strict_schema

T = TypeVar("T", bound=BaseModel)
MAX_TOOL_OUTPUT = 24_000


@dataclass
class Tool:
    name: str
    description: str
    input_schema: dict[str, Any]
    handler: Callable[[dict[str, Any]], str]

    def spec(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "description": self.description,
            "input_schema": self.input_schema,
        }


@dataclass
class AgentResult(Generic[T]):
    result: T | None
    turns: int
    messages: list[dict[str, Any]] = field(default_factory=list)
    tool_calls: list[dict[str, Any]] = field(default_factory=list)


def _clip(text: str) -> str:
    if len(text) <= MAX_TOOL_OUTPUT:
        return text
    return text[:MAX_TOOL_OUTPUT] + f"\n...[output truncated, {len(text)} chars total]"


def run_agent(
    client: ModelClient,
    role: str,
    system: str,
    task: str,
    tools: list[Tool],
    result_schema: type[T],
    *,
    max_turns: int = 30,
    tags: dict[str, str] | None = None,
    submit_description: str = "Submit the final result. Call this exactly once, when done.",
    on_submit: Callable[[T], str | None] | None = None,
) -> AgentResult[T]:
    submit = Tool("submit", submit_description, strict_schema(result_schema), lambda _: "")
    all_tools = [*tools, submit]
    by_name = {t.name: t for t in all_tools}
    messages: list[dict[str, Any]] = [{"role": "user", "content": task}]
    calls: list[dict[str, Any]] = []
    for turn in range(1, max_turns + 1):
        remaining = max_turns - turn
        req = client.request(role, system, messages, tools=[t.spec() for t in all_tools], tags=tags)
        response = client.complete(req)
        messages.append({"role": "assistant", "content": response.content})
        uses = response.tool_uses
        if not uses:
            messages.append(
                {
                    "role": "user",
                    "content": "Continue with tool calls. When you are done, call `submit`.",
                }
            )
            continue
        results: list[dict[str, Any]] = []
        submitted: T | None = None
        for use in uses:
            name, args, use_id = use.get("name", ""), use.get("input") or {}, use["id"]
            calls.append({"turn": turn, "tool": name, "input": args})
            if name == "submit":
                try:
                    candidate = result_schema.model_validate(args)
                    problem = on_submit(candidate) if on_submit is not None else None
                    if problem:
                        results.append(
                            {
                                "type": "tool_result",
                                "tool_use_id": use_id,
                                "content": f"Submission rejected: {problem}",
                                "is_error": True,
                            }
                        )
                    else:
                        submitted = candidate
                        results.append(
                            {"type": "tool_result", "tool_use_id": use_id, "content": "ok"}
                        )
                except ValidationError as exc:
                    results.append(
                        {
                            "type": "tool_result",
                            "tool_use_id": use_id,
                            "content": "Invalid submission: "
                            + describe_validation_error(exc)[:3000],
                            "is_error": True,
                        }
                    )
                continue
            tool = by_name.get(name)
            if tool is None:
                out, err = f"Unknown tool {name!r}", True
            else:
                try:
                    out, err = tool.handler(args), False
                except ToolError as exc:
                    out, err = f"Error: {exc}", True
            if remaining <= 3:
                out += f"\n\n[{remaining} turns left: finish and call `submit` soon.]"
            block: dict[str, Any] = {
                "type": "tool_result",
                "tool_use_id": use_id,
                "content": _clip(out),
            }
            if err:
                block["is_error"] = True
            results.append(block)
        messages.append({"role": "user", "content": results})
        if submitted is not None:
            return AgentResult(submitted, turn, messages, calls)
    raise ModelError(f"{role}: no valid submission within {max_turns} turns")


class ToolError(Exception):
    """A tool call that failed in a way the model should see and recover from."""


# ----------------------------------------------------------------- file tools on a tree


class TreeTools:
    """Read-only (and optionally writable) tools confined to one working tree."""

    def __init__(
        self,
        root: Path,
        writable: bool = False,
        write_guard: Callable[[str], str | None] | None = None,
    ) -> None:
        self.root = root.resolve()
        self.writable = writable
        self.write_guard = write_guard

    def _resolve(self, rel: str) -> Path:
        rel = rel.strip().lstrip("/")
        path = (self.root / rel).resolve()
        if path != self.root and self.root not in path.parents:
            raise ToolError(f"path {rel!r} is outside the repository")
        if ".git" in Path(rel).parts:
            raise ToolError("the .git folder is not accessible")
        return path

    def read_file(self, args: dict[str, Any]) -> str:
        path = self._resolve(str(args.get("path", "")))
        if not path.is_file():
            raise ToolError(f"no such file: {args.get('path')}")
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
        try:
            start = max(int(args.get("start_line") or 1), 1)
            end = min(int(args.get("end_line") or start + 399), len(lines), start + 599)
        except (TypeError, ValueError) as exc:
            raise ToolError("start_line and end_line must be whole numbers") from exc
        body = "\n".join(f"{i:5d}  {lines[i - 1]}" for i in range(start, end + 1))
        return f"{args.get('path')} lines {start}-{end} of {len(lines)}\n{body}"

    def list_dir(self, args: dict[str, Any]) -> str:
        path = self._resolve(str(args.get("path", ".")))
        if not path.is_dir():
            raise ToolError(f"no such directory: {args.get('path')}")
        entries = sorted(
            p.name + ("/" if p.is_dir() else "")
            for p in path.iterdir()
            if p.name != ".git" and p.name != "__pycache__"
        )
        return "\n".join(entries) or "(empty)"

    def search(self, args: dict[str, Any]) -> str:
        pattern = str(args.get("pattern", ""))
        glob = str(args.get("glob") or "")
        try:
            re.compile(pattern)
        except re.error as exc:
            raise ToolError(f"bad regex: {exc}") from exc
        cmd = ["git", "grep", "-n", "-I", "-E", "--untracked", pattern]
        if glob:
            cmd += ["--", glob]
        proc = subprocess.run(cmd, cwd=self.root, capture_output=True, text=True, check=False)
        lines = proc.stdout.splitlines()
        if not lines:
            return "no matches"
        shown = lines[:200]
        more = f"\n... {len(lines) - 200} more matches" if len(lines) > 200 else ""
        return "\n".join(shown) + more

    def write_file(self, args: dict[str, Any]) -> str:
        rel = str(args.get("path", ""))
        self._check_write(rel)
        path = self._resolve(rel)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(str(args.get("content", "")), encoding="utf-8")
        return f"wrote {rel}"

    def replace_in_file(self, args: dict[str, Any]) -> str:
        rel = str(args.get("path", ""))
        self._check_write(rel)
        path = self._resolve(rel)
        if not path.is_file():
            raise ToolError(f"no such file: {rel}")
        text = path.read_text(encoding="utf-8")
        old, new = str(args.get("old", "")), str(args.get("new", ""))
        count = text.count(old) if old else 0
        if count != 1:
            raise ToolError(f"`old` must occur exactly once in {rel}; found {count} times")
        path.write_text(text.replace(old, new, 1), encoding="utf-8")
        return f"edited {rel}"

    def _check_write(self, rel: str) -> None:
        if not self.writable:
            raise ToolError("this tree is read-only")
        if self.write_guard is not None:
            problem = self.write_guard(rel.strip().lstrip("/"))
            if problem:
                raise ToolError(problem)

    def tools(self) -> list[Tool]:
        obj = {"type": "object", "additionalProperties": False}
        out = [
            Tool(
                "read_file",
                "Read a text file of the repository, with line numbers (up to 600 lines per call).",
                {
                    **obj,
                    "properties": {
                        "path": {"type": "string"},
                        "start_line": {"type": "integer"},
                        "end_line": {"type": "integer"},
                    },
                    "required": ["path"],
                },
                self.read_file,
            ),
            Tool(
                "list_dir",
                "List a directory of the repository.",
                {**obj, "properties": {"path": {"type": "string"}}, "required": ["path"]},
                self.list_dir,
            ),
            Tool(
                "search",
                "Search the repository with an extended regular expression (git grep -E). "
                "Optional `glob` limits the paths, e.g. 'src/**/*.py'.",
                {
                    **obj,
                    "properties": {"pattern": {"type": "string"}, "glob": {"type": "string"}},
                    "required": ["pattern"],
                },
                self.search,
            ),
        ]
        if self.writable:
            out += [
                Tool(
                    "replace_in_file",
                    "Replace one exact occurrence of `old` with `new` in a file.",
                    {
                        **obj,
                        "properties": {
                            "path": {"type": "string"},
                            "old": {"type": "string"},
                            "new": {"type": "string"},
                        },
                        "required": ["path", "old", "new"],
                    },
                    self.replace_in_file,
                ),
                Tool(
                    "write_file",
                    "Create or overwrite a whole file.",
                    {
                        **obj,
                        "properties": {"path": {"type": "string"}, "content": {"type": "string"}},
                        "required": ["path", "content"],
                    },
                    self.write_file,
                ),
            ]
        return out


def dumps(value: Any) -> str:
    return json.dumps(value, indent=2, ensure_ascii=False)
