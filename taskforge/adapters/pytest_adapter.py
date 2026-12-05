"""pytest adapter: fixed ini file, no cache, no plugin autoload, xunit1 JUnit XML."""

from __future__ import annotations

import shlex

from taskforge.adapters.base import TestAdapter


class PytestAdapter(TestAdapter):
    scheme = "pytest"

    def config_files(self) -> dict[str, str]:
        ini = self.profile.test.pytest_ini or "[pytest]\n"
        return {"pytest.ini": ini}

    def run_command(self, config_dir: str, junit_path: str, targets: list[str]) -> str:
        workdir = self.profile.environment.workdir
        args = " ".join(shlex.quote(t) for t in targets)
        return (
            "PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python -m pytest "
            f"-c {config_dir}/pytest.ini --rootdir={workdir} -p no:cacheprovider "
            f"-o junit_family=xunit1 --junitxml={junit_path} -q -rN {args}"
        )
