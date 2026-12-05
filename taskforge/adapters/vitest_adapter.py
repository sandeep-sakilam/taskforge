"""vitest adapter: a fixed config file (no imports, so it loads from outside the repository),
the repository's own vitest binary, and a JUnit XML report next to the default output."""

from __future__ import annotations

import shlex

from taskforge.adapters.base import TestAdapter


class VitestAdapter(TestAdapter):
    scheme = "vitest"

    def config_files(self) -> dict[str, str]:
        config = self.profile.test.vitest_config or "export default { test: { watch: false } };\n"
        return {"vitest.config.mjs": config}

    def run_command(self, config_dir: str, junit_path: str, targets: list[str]) -> str:
        workdir = self.profile.environment.workdir
        args = " ".join(shlex.quote(t) for t in targets)
        return (
            f"CI=1 NO_COLOR=1 {workdir}/node_modules/.bin/vitest run --config {config_dir}/vitest.config.mjs "
            f"--root {workdir} --reporter=default --reporter=junit "
            f"--outputFile.junit={junit_path} {args}"
        )
