# TaskForge

TaskForge turns a real open-source repository into realistic, verified feature-development tasks for evaluating AI coding systems, packaged for Harbor 0.25.
A task ships only if 13 automatic gates prove it: it fails before and passes after, it breaks nothing, its tests catch broken and plausible-but-wrong code, and the feature is new upstream.
Every model call is recorded, so anyone can regenerate the tasks byte for byte without an API key.

Built for Track 1 (Coding Task Factory) of the Innodata AI Hackathon 2026. Pilot repository: `pallets/click` at `8.5.1` (`cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`).

## Judge quickstart

You need Python 3.12, `make`, git and Docker (Linux, or Docker Desktop). No API key, no `.env`.

```bash
git clone https://github.com/sandeep-sakilam/taskforge.git
cd taskforge
make reproduce   # regenerate the 25 tasks in tasks/ from the recorded runs and compare byte for byte (no keys, no Docker)
make validate    # the organisers' harbor nop and oracle commands on every task (Docker)
```

`make validate` runs exactly these two commands for each task folder:

```bash
harbor run -p <task_dir> -a nop -k 1 -o <out_dir> --no-delete -y      # reward must be 0.0
harbor run -p <task_dir> -a oracle -k 1 -o <out_dir> --no-delete -y   # reward must be 1.0
```

It then prints a pass or fail table. Job folders go to `jobs/validate/`. `make install`
(run automatically) creates `.venv` with TaskForge, `harbor==0.25.*` and the dev tools, using `uv` if present
and `pip` otherwise.

**Where to look:**

| What | Where |
| --- | --- |
| The 21 click task packages (zod and jsoncpp tasks are beside them) | [`tasks/click-8.5.1/`](tasks/click-8.5.1/) |
| The 2 zod task packages (TypeScript, the reusability proof) | [`tasks/zod-v4.5.4/`](tasks/zod-v4.5.4/) |
| The 2 jsoncpp task packages (C++, CMake and ctest) | [`tasks/jsoncpp-1.9.8/`](tasks/jsoncpp-1.9.8/) |
| Evidence per task (one JSON per gate, Harbor logs, decoys) | `tasks/<repo>-<tag>/<task>/evidence/` |
| Evidence summary: rewards, repeats, mutation, decoys, upstream, funnel, variation | [`EVIDENCE.md`](EVIDENCE.md) (click), [`EVIDENCE_CLICK_R4.md`](EVIDENCE_CLICK_R4.md) (second click run), [`EVIDENCE_CLICK_R5.md`](EVIDENCE_CLICK_R5.md) (issue-grounded click run), [`EVIDENCE_CLICK_R6.md`](EVIDENCE_CLICK_R6.md) (fourth click run), [`EVIDENCE_ZOD.md`](EVIDENCE_ZOD.md) (zod), [`EVIDENCE_JSONCPP.md`](EVIDENCE_JSONCPP.md) (jsoncpp) |
| Yield and cost across runs | [`STATS.md`](STATS.md) |
| HTML reports of the submitted runs (open in a browser) | [`runs/click-8.5.1-r3/report/index.html`](runs/click-8.5.1-r3/report/index.html), [`runs/zod-v4.5.4-r1/report/index.html`](runs/zod-v4.5.4-r1/report/index.html), [`runs/jsoncpp-1.9.8-r2/report/index.html`](runs/jsoncpp-1.9.8-r2/report/index.html), [`runs/click-8.5.1-r5/report/index.html`](runs/click-8.5.1-r5/report/index.html), [`runs/click-8.5.1-r6/report/index.html`](runs/click-8.5.1-r6/report/index.html) |
| Run manifest: commits, images, models, cost, tokens | [`runs/click-8.5.1-r3/manifest.json`](runs/click-8.5.1-r3/manifest.json) |
| Technical explanation, including every declared tool and model | [`docs/TECHNICAL.md`](docs/TECHNICAL.md) |
| Design specification | [`SPEC.md`](SPEC.md) |
| Decisions taken during the build, and manual fixes (none) | [`DECISIONS.md`](DECISIONS.md), [`MANUAL_FIXES.md`](MANUAL_FIXES.md) |

**Other no-key commands:**

```bash
make demo                      # replay one task end to end, stage by stage (a few seconds)
scripts/check_fresh_clone.sh   # clone into a temp folder with no .env, run make reproduce + make validate, print a summary
make check                     # lint, format, mypy strict, unit tests
make e2e                       # Docker end-to-end tests on a small fixture repository
```

`scripts/check_fresh_clone.sh` clones this checkout's committed HEAD (or a path or URL and ref
you give it) and exits non-zero on any failure. `SKIP_VALIDATE=1` skips the Docker part;
`KEEP=1` keeps the clone. Behind a TLS-intercepting proxy, pass its CA as
`TASKFORGE_EXTRA_CA_FILE`, the only setting it keeps.

## Running a fresh generation (needs model credits)

1. Copy `.env.example` to `.env`, or export the variables in your shell:

   ```bash
   TASKFORGE_MODEL_BACKEND=anthropic
   TASKFORGE_LLM_API_KEY=...       # Anthropic API key
   TASKFORGE_BUDGET_USD=50         # hard stop: no live model call starts once reached
   ```

2. Run the whole pipeline: intake, capability map, ideation, specs, blind implementer and test
   writer, reconciliation, packaging, gauntlet G1–G13 and report.

   ```bash
   .venv/bin/taskforge run --profile profiles/click.yaml --run-id my-run --count 5
   ```

   - Stage outputs and the report (`report/index.html`) go to `runs/my-run/`.
   - `taskforge report --profile profiles/click.yaml --run-id my-run --published --evidence EVIDENCE.md` rewrites `EVIDENCE.md`.
   - Accepted tasks are copied to `tasks/click-8.5.1/` (`--no-publish` to skip).
   - Every model call is recorded in `cache/llm/`, so the run can be replayed later.
   - The run is resumable: running the same command again continues where it stopped.
   - `--avoid-prior` makes a further run on the same base explore new features: the
     candidates of earlier runs are listed in its ideation prompt and filtered out (recorded
     in `runs/my-run/prior.json`).
   - `taskforge stats` (or `taskforge stats --out STATS.md`) compares yield and cost across
     the committed runs.
   - `--issues issues/click-open-issues-2026-12-06.json` (or `--fetch-issues`) grounds
     ideation in the upstream project's open feature requests; each candidate may cite the
     issue it implements (`inspired_by`), shown in the evidence file. `taskforge issues
     --profile profiles/click.yaml --out FILE` takes a fresh snapshot from the GitHub API
     (`GITHUB_TOKEN` optional).

3. Calibrate difficulty (G14).
   - Each task gets 3 independent solver attempts. The solver sees only `instruction.md`, and Harbor grades each attempt with the task's own verifier.
   - Failed attempts are triaged.
   - The tasks are re-packaged with `difficulty` and `solve_rate` in `task.toml`.

   ```bash
   .venv/bin/taskforge calibrate tasks -k 3
   ```

   - Calibration uses the model layer and its budget, plus Docker.
   - Results go to `runs/<run>/calibration/` and `runs/<run>/calibration.json`.
   - `make reproduce` replays every attempt from the cache.
   - To try a third-party agent with your own keys, run it directly through Harbor: `harbor run -p tasks/<repo>-<tag>/<task> -a <agent> -m <model> -k 3`.

The pipeline can also run in a container that uses the host's Docker:

```bash
docker compose run --rm taskforge run --profile profiles/click.yaml --run-id my-run --count 5
```

The repository is mounted at the same absolute path inside the container, so Harbor's bind
mounts resolve. Stages can also be run one at a time: `.venv/bin/taskforge --help` lists
`intake`, `capability-map`, `ideate`, `spec`, `implement`, `write-tests`, `package`, `validate`,
`report`, `reproduce`, `publish` and `doctor`.

To point TaskForge at another repository, write a profile (see `profiles/click.yaml` and
`profiles/schema.json`): build and test commands, test-ID format, paths, style notes, feature
families and limits. The pipeline code has nothing specific to click.

## What Sandeep must provide

- Model access for the real run: an Anthropic API key from the event's credits, set as `TASKFORGE_LLM_API_KEY` in the session environment, or a logged-in coding-agent CLI.
- Registering on Hack2skill and creating the team before 6 Dec, 11:59 PM IST.
- Keeping the GitHub repo public, allowing direct pushes to `main`, turning off the email-privacy push block, and verifying the email on the account.
- Adding the organiser files (participant guide `.docx`, idea deck template `.pptx`, any example task) to `docs/organizer/` unchanged.
- Running `make validate` once on his own machine with Docker Desktop, as a judge would.
- Recording and uploading the demo video (script: [`docs/DEMO_SCRIPT.md`](docs/DEMO_SCRIPT.md)).
- Running `.venv/bin/python scripts/fill_idea_deck.py` once the template is in `docs/organizer/`, then checking the result in PowerPoint. The text is in [`docs/IDEA_DECK.md`](docs/IDEA_DECK.md), and the output goes to `build/IDEA_DECK.pptx`.
- Filling in the team name.
- Making the submission on the Participant Dashboard.
