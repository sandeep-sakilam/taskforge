from pathlib import Path

import pytest

from taskforge.execution import ExecCacheMiss, ExecRequest, ExecResult, Executor


def _req(**kw: object) -> ExecRequest:
    base: dict[str, object] = {"image": "img:1", "script": "echo hi", "files": {"a": "1"}}
    base.update(kw)
    return ExecRequest(**base)  # type: ignore[arg-type]


def test_key_is_content_addressed() -> None:
    assert _req().key == _req(label="other", timeout_sec=5).key
    assert _req().key != _req(script="echo bye").key
    assert _req().key != _req(files={"a": "2"}).key
    assert _req().key != _req(network=True).key
    assert _req().key != _req(repeat=1).key


def test_replay_miss_is_loud(tmp_path: Path) -> None:
    ex = Executor(tmp_path, mode="replay")
    with pytest.raises(ExecCacheMiss, match="replay mode"):
        ex.run(_req(label="demo"))


def test_replay_returns_recorded_result(tmp_path: Path) -> None:
    req = _req()
    recorded = ExecResult(key=req.key, exit_code=0, stdout="hi\n", outputs={"x": "y"})
    Executor(tmp_path, mode="live")._store(recorded)
    ex = Executor(tmp_path, mode="replay")
    got = ex.run(req)
    assert got == recorded
    assert ex.cache_hits == 1
    assert req.key in ex.used_keys
    # stored bytes are deterministic
    path = tmp_path / "exec" / f"{req.key}.json.gz"
    first = path.read_bytes()
    Executor(tmp_path)._store(recorded)
    assert path.read_bytes() == first
