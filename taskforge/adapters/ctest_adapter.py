"""ctest adapter for CMake repositories (C++).

The repository's test executables (e.g. jsoncpp's `jsoncpp_test`) run every test case in one
process, so `ctest` alone would report one result for the whole suite. Instead, a fixed runner
script builds the tree, lists each executable's test cases (`--list-tests`) and writes a
`CTestTestfile.cmake` with one ctest test per case (`<exe> --test <case>`), named
`<test file>::<case>`. A test file other than the repository's own suites (the hidden feature
tests) is compiled into its own executable with the profile's `feature_compile` command.

ctest writes the JUnit report (`--output-junit`); the runner then rewrites each test case's
`classname` to the test file and `name` to the case, the `<classname>::<name>` form the task
grader (`grade.py`, scheme "vitest") already reads, so the grader shipped in every task stays
the same for every language.

If the build fails, nothing runs: no report is written, so every test counts as failed.
"""

from __future__ import annotations

import shlex

from taskforge.adapters.base import TestAdapter

RUNNER = r"""#!/bin/bash
# TaskForge ctest runner (generated from the repository profile).
# Usage: taskforge_ctest.sh CONFIG_DIR JUNIT_PATH TARGET...
set -u
CFG=$1
JUNIT=$2
shift 2
OUT=/tmp/taskforge-ctest
rm -rf "$OUT"
mkdir -p "$OUT"
rm -f "$JUNIT"
if ! ( __BUILD__ ) > "$OUT/build.log" 2>&1; then
  tail -c 6000 "$OUT/build.log"
  echo "TASKFORGE: build failed"
  exit 2
fi
: > "$OUT/CTestTestfile.cmake"
n=0
for target in "$@"; do
  n=$((n + 1))
  case "$target" in
__SUITES__
    *)
      bin=$OUT/feature_$n
      file=$target
      if ! ( __FEATURE_COMPILE__ ) > "$OUT/compile_$n.log" 2>&1; then
        tail -c 6000 "$OUT/compile_$n.log"
        echo "TASKFORGE: test file failed to compile: $target"
        continue
      fi
      ;;
  esac
  if [ ! -x "$bin" ]; then
    echo "TASKFORGE: no test executable for $target"
    continue
  fi
  "$bin" --list-tests 2> /dev/null | while IFS= read -r name; do
    [ -n "$name" ] || continue
    printf 'add_test([=[%s::%s]=] "%s" "--test" [=[%s]=])\n' "$target" "$name" "$bin" "$name"
    printf 'set_tests_properties([=[%s::%s]=] PROPERTIES TIMEOUT 120)\n' "$target" "$name"
  done >> "$OUT/CTestTestfile.cmake"
done
if ! grep -q add_test "$OUT/CTestTestfile.cmake"; then
  echo "TASKFORGE: no tests were found"
  exit 3
fi
ctest --test-dir "$OUT" -j"$(nproc)" --output-junit "$OUT/ctest.xml" --output-on-failure \
  > "$OUT/ctest.log" 2>&1
rc=$?
tail -c 20000 "$OUT/ctest.log"
python3 - "$OUT/ctest.xml" "$JUNIT" <<'PY'
import sys
import xml.etree.ElementTree as ET

src, dest = sys.argv[1], sys.argv[2]
tree = ET.parse(src)
for case in tree.getroot().iter("testcase"):
    name = case.get("name", "")
    if "::" in name:
        file, _, test = name.partition("::")
        case.set("classname", file)
        case.set("name", test)
tree.write(dest, encoding="utf-8", xml_declaration=True)
PY
exit $rc
"""


def render_runner(build: str, suites: dict[str, str], feature_compile: str) -> str:
    cases = "\n".join(
        f"    {shlex.quote(file)}) bin=$PWD/{exe} ;;" for file, exe in sorted(suites.items())
    )
    compile_cmd = feature_compile.format(file='"$file"', bin='"$bin"', cfg='"$CFG"')
    return (
        RUNNER.replace("__BUILD__", build)
        .replace("__SUITES__", cases)
        .replace("__FEATURE_COMPILE__", compile_cmd)
    )


class CtestAdapter(TestAdapter):
    # The rewritten report uses the <classname>::<name> id form (see the module docstring).
    scheme = "vitest"
    RUNNER_NAME = "taskforge_ctest.sh"

    def config_files(self) -> dict[str, str]:
        spec = self.profile.test.ctest
        if spec is None:
            raise ValueError("the ctest adapter needs test.ctest in the profile")
        return {
            self.RUNNER_NAME: render_runner(spec.build_command, spec.suites, spec.feature_compile),
            "taskforge_feature.h": spec.feature_header,
            "taskforge_main.cpp": spec.feature_main,
        }

    def run_command(self, config_dir: str, junit_path: str, targets: list[str]) -> str:
        args = " ".join(shlex.quote(t) for t in targets)
        return f"bash {config_dir}/{self.RUNNER_NAME} {config_dir} {junit_path} {args}"
