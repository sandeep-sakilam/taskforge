import pytest

from taskforge.config import load_dotenv, load_settings


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch):
    for name in (
        "TASKFORGE_LLM_API_KEY",
        "TASKFORGE_MODEL_BACKEND",
        "TASKFORGE_BUDGET_USD",
        "TASKFORGE_EXEC_MODE",
    ):
        monkeypatch.delenv(name, raising=False)


def test_replay_is_default_without_credentials(tmp_path) -> None:
    settings = load_settings(root=tmp_path)
    assert settings.backend == "replay"
    assert settings.budget_usd == 30


def test_key_selects_anthropic_and_is_not_in_repr(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("TASKFORGE_LLM_API_KEY", "sk-test-secret")
    settings = load_settings(root=tmp_path)
    assert settings.backend == "anthropic"
    assert "sk-test-secret" not in repr(settings)


def test_dotenv_is_read(tmp_path) -> None:
    (tmp_path / ".env").write_text("# c\nTASKFORGE_BUDGET_USD=7\nTASKFORGE_MODEL_BACKEND='mock'\n")
    assert load_dotenv(tmp_path / ".env")["TASKFORGE_BUDGET_USD"] == "7"
    settings = load_settings(root=tmp_path)
    assert settings.budget_usd == 7
    assert settings.backend == "mock"


def test_bad_backend_rejected(tmp_path) -> None:
    with pytest.raises(ValueError):
        load_settings(root=tmp_path, backend="nope")
