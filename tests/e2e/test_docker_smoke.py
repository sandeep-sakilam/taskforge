import subprocess

import pytest


@pytest.mark.docker
def test_docker_runs_a_container() -> None:
    out = subprocess.run(
        ["docker", "run", "--rm", "python:3.12-slim", "python", "-c", "print('ok')"],
        capture_output=True,
        text=True,
        timeout=300,
        check=True,
    )
    assert out.stdout.strip() == "ok"
