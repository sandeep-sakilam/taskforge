import dataclasses
from pathlib import Path

import pytest

from taskforge.config import Settings, load_dotenv, load_settings

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture()
def e2e_settings(tmp_path: Path) -> Settings:
    """Settings rooted in a temp folder, keeping the repo's optional extra CA for builds."""
    settings = load_settings(root=tmp_path, backend="mock")
    extra = settings.extra_ca_file or load_dotenv(ROOT / ".env").get("TASKFORGE_EXTRA_CA_FILE")
    return dataclasses.replace(settings, extra_ca_file=extra or None)
