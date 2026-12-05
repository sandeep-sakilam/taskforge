from click.testing import CliRunner

from taskforge import __version__
from taskforge.cli import cli


def test_version() -> None:
    result = CliRunner().invoke(cli, ["--version"])
    assert result.exit_code == 0
    assert __version__ in result.output


def test_doctor_defaults_to_replay_without_key(monkeypatch, tmp_path) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("TASKFORGE_LLM_API_KEY", raising=False)
    monkeypatch.delenv("TASKFORGE_MODEL_BACKEND", raising=False)
    result = CliRunner().invoke(cli, ["doctor"])
    assert result.exit_code == 0, result.output
    assert "model backend: replay" in result.output
    assert "api key present: no" in result.output
