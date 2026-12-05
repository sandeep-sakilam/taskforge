# Harbor 0.25 facts (confirmed from the installed package)

Confirmed against `harbor==0.25.0` installed with pip: its `harbor tasks init` output, its
source under `site-packages/harbor/`, and a trial run of a throwaway task. TaskForge follows
these facts; `DECISIONS.md` records the choices built on them.

| Fact | Where it was confirmed | What TaskForge does |
| --- | --- | --- |
| `harbor tasks init` writes `instruction.md`, `task.toml`, `environment/Dockerfile`, `solution/solve.sh`, `tests/test.sh` (plus an optional `tests/Dockerfile` and `tests/test_outputs.py`) | `harbor tasks init demo-task` | Same layout, no `tests/Dockerfile` |
| `task.toml` uses `schema_version = "1.4"` with `[task]` (package info), `[metadata]` (free-form), `[verifier]`, `[agent]`, `[environment]`, `[solution.env]` sections | init template; `harbor/models/task/config.py` | Same sections |
| `[task].name` must be `org/name` | `PackageInfo` validator in `models/task/config.py` | `taskforge/click-<slug>` |
| The verifier runs in the agent's container when `[verifier].environment_mode = "shared"`; the init template defaults to `"separate"` (a fresh container from `tests/Dockerfile` or a copy of the environment) | `models/task/verifier_mode.py` | `environment_mode = "shared"`: the tests must see the agent's changes in `/app` |
| Tests are uploaded to `/tests/` after the agent finishes; `tests/test.sh` is executed there | `verifier/verifier.py`, `EnvironmentPaths.tests_dir` | `test.sh`, `grade.py`, the feature test file and the two JSON lists live in `/tests/` |
| The oracle agent uploads `solution/` to `/solution/` and runs `solution/solve.sh` | `agents/oracle.py` | `solve.sh` runs `git apply /solution/solution.patch` in `/app` |
| The nop agent does nothing | `agents/nop.py` | Baseline run |
| Reward is read from `/logs/verifier/reward.json` if present, else `/logs/verifier/reward.txt` (a single float). A missing or empty file is an error (null reward) | `verifier/verifier.py` | `test.sh` writes `reward.txt` first as 0.0 and overwrites it only after grading; details go to `grading.json`, never `reward.json` |
| `/logs/verifier/` is mounted from the trial folder, so everything written there (JUnit XML, logs, `grading.json`) is kept in `<job>/<trial>/verifier/` | `EnvironmentPaths` docstring; trial run | Evidence is collected from there |
| Job output: `<out>/<timestamp>/result.json` (aggregate) and `<out>/<timestamp>/<trial>/result.json` with `verifier_result.rewards.reward` and `exception_info` | trial run of a throwaway task | `make validate` parses the per-trial `result.json` |
| `[environment].network_mode` is `public`, `no-network` or `allowlist` (`allow_internet` is deprecated) | `NetworkMode` in `models/task/config.py` | `public` (agents may need their own API access); the network-off gate G7 runs separately with `docker run --network none` |
| The environment image is built by `docker compose build` with `environment/` as the build context | `environments/docker/docker.py` | The optional extra-CA hook reads `*.crt` from `environment/` (gitignored, absent for judges) |
| `.harborignore` filters only the files uploaded from `tests/` and `solution/` | `models/task/file_filter.py` | Not used |
| `--no-delete` (the organisers' flag) still runs `docker compose down` after the trial but keeps the built image (`--delete` adds `--rmi local --volumes`) | `DockerEnvironment.stop` in `environments/docker/docker.py`; `cli/jobs.py` | Repeated validation reuses the image; no containers are left running |
| `harbor run -p <task> -a <agent> -k 1 -o <out> --no-delete -y` is a job with one trial; `-o` is the jobs folder | `cli/jobs.py`; trial run | `make validate` runs exactly this command, one output folder per task and agent under `jobs/validate/` |

## Difficulty calibration (F18)

| Fact | Where confirmed | TaskForge use |
| --- | --- | --- |
| The oracle agent uploads the task's `solution/` folder and runs `solution/solve.sh`, whatever the script does | `agents/oracle.py` (`_resolve_solution_paths`, the solve-script upload and run) | `taskforge calibrate` grades each independent solver attempt through Harbor: a temporary copy of the task with the attempt's diff as `solution/solution.patch`, run with the organisers' `harbor run -a oracle -k 1 ... --no-delete -y`, so the task's own verifier and `grade.py` give the reward |
| Installed third-party agents (for example `claude-code`, `codex`, `aider`) take their model credentials from the caller's environment | `agents/installed/`, `agents/agent_auth_resolution.py` | Not run by TaskForge: its model calls go only through its own model layer and budget. Judges with their own keys can run `harbor run -p <task> -a <agent> -m <model> -k 3` on any task |
