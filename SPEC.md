# TaskForge: A Verified Coding Task Factory

Dec 5, 2026 · @Sandeep

## Summary

TaskForge turns a real open-source repository into **realistic, verified feature-development tasks** for evaluating AI coding systems. It reads the repository at a pinned release commit, maps what the code can do, plans several substantively different features, writes a requirement document for each, builds a reference implementation and hidden tests **independently from that requirement**, and then puts every task through a set of automatic checks. A task ships only if the checks prove three things: it is valid (fails before, passes after, breaks nothing), its tests are strong (they catch deliberately broken and plausible-but-wrong implementations), and it is new (the feature does not exist upstream). Every task is packaged for the Harbor framework (0.25.x).

This is the build for **Track 1 (Coding Task Factory) of the Innodata AI Hackathon 2026** on Hack2skill. The pilot repository is **pallets/click** at release **8.5.1**.

**The problem we solve.** Benchmarks for AI coding systems go stale and leak into training data, so fresh tasks are always needed. Hand-written tasks are slow to make and often quietly broken: the tests pass a wrong solution, the requirement leaves out something the tests check, or the "new" feature already exists. A factory is only useful if it can **prove each task is sound without a human reading every line**. TaskForge's answer is a validation gauntlet that produces machine-checkable evidence for every task, plus a record-and-replay design so anyone can regenerate the same tasks and re-run the evidence. In short, it automates the checking that SWE-bench Verified did by hand, and it produces features that have never existed upstream, so models can't have seen them in training.

**Design principles** (every later section follows from these):

1. **Factory, not handcraft.** Every task comes out of the pipeline. Nobody edits a generated task by hand. If a manual fix ever happens, it is logged in `MANUAL_FIXES.md` with the reason, and the pipeline is changed so the fix isn't needed again.
2. **Requirement first, then two independent builders.** A structured feature spec is written first. The reference implementation and the hidden tests are each written from that spec alone, by separate model calls that never see each other's output. Where they disagree, the spec decides. This is what stops tests from simply mirroring one implementation.
3. **Prove it, don't claim it.** Every claim about a task (fails before, passes after, tests catch broken code, feature is new, task is not a renamed copy of another) is backed by an automatic check whose logs are saved with the task.
4. **The agent sees only `instruction.md`.** Nothing the evaluated system sees may reveal the solution or the tests. Every test checks only behaviour that `instruction.md` states.
5. **Realistic changes.** Each feature reads like a pull request the maintainers could accept. It follows the project's own style, public API conventions, docs and changelog, and it touches only source, docs and changelog (no new dependencies).
6. **Variation is measured, not asserted.** The five tasks differ in what they do, which code they touch and which tests they need. Similarity is computed and shown in a matrix. Near-duplicates are rejected.
7. **Repeatable by anyone, with no keys.** Every model call is recorded. `make reproduce` replays the recorded calls and regenerates byte-identical task packages without an API key. `make validate` re-runs every Harbor check with only Docker installed.
8. **One strategy, any repository.** Everything specific to a repository (build, test command, test-ID format, style notes, feature families) lives in a repository profile file. click is the main repository; a zod profile in the submission build proves the same pipeline works on another language, and jsoncpp follows for the finale.
9. **Fail closed, with reasons.** A task that fails any required check is rejected, never shipped "mostly working". Every rejection is logged with its reason, and the report shows the funnel from candidates to shipped tasks.

## Hackathon submission requirements (hard constraints)

Registration and submission both close **6 Dec 2026, 11:59 PM IST**, through the Hack2skill Participant Dashboard. Judges evaluate from **7 to 14 Dec**. Finalists get mentoring on **15 Dec** and present live at the Grand Finale in New Delhi on **20 Dec**.

**Organiser rules for Track 1** (from the participant guide; these override anything else in this file):

1. The pipeline must be **automated**: it reads a supplied repository and produces task packages. Hand-crafted tasks don't count.
2. Tasks are **new feature development or changes to existing behaviour**. Bug fixes are out of scope. Every task starts from a **real, unmodified commit** where all existing tests pass.
3. Use exactly one of the three starter repositories. We use **pallets/click** (Python, pytest; `pip install -e .`, `pytest`).
4. Starting commit: a real, recent, stable commit, ideally a release tag. We use **`8.5.1` = `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`**. The full 40-character hash goes in `task.toml` under `base_commit`. **Generated features must not exist upstream.**
5. Produce **5 distinct, substantively different tasks** from the one repository. Rewording or renaming doesn't count as variation.
6. The pipeline may be written in any language (we use Python). Every generated task must run on the repository's own language, dependencies and test runner.
7. **Harbor 0.25.x** (`pip install "harbor==0.25.*"`). Docker must be running, and Harbor runs everything in containers.
8. Each task folder has: `instruction.md` (the only file the evaluated AI sees), `solution/` (the reference implementation as a patch), `tests/` (new feature tests, the list of existing regression tests, the test runner, `tests/fail_to_pass.json` and `tests/pass_to_pass.json`), `environment/` (a Dockerfile that builds the repository at the recorded commit), and `task.toml` (repository, base commit hash, licence).
9. Validation, as judges will run it:
   - Baseline: `harbor run -p <task_dir> -a nop -k 1 -o <out_dir> --no-delete -y` must give reward **0.0** (feature tests fail, regression tests pass).
   - Oracle: `harbor run -p <task_dir> -a oracle -k 1 -o <out_dir> --no-delete -y` must give reward **1.0**.
   - Reward rule: if any regression test fails, the reward is 0.0. If all feature tests pass, it is 1.0. Otherwise it is the share of feature tests that pass. A null reward means the environment crashed.
10. Tests must not need network access or real credentials. Tasks must not create or exploit vulnerabilities.
11. **Every tool and model used must be declared** in the technical documentation, including the tools used to build TaskForge itself.

**Guidance from the organisers' 19 Nov explainer session** (Innodata's AI architect; the written guide above wins where they differ):

- **The factory is the product, not the tasks.** The pipeline must be reusable: they want to switch it to a different repository and still get tasks. A pipeline fixed to one repository misses the point. This is why the zod reusability proof (F15) is in the submission build.
- **Originality means the guards and checkpoints inside the pipeline.** They asked directly for "different guards, checkpoints" as the original part. This is the validation gauntlet, and the demo and deck must make it the centre of the story.
- **Variation:** two tasks that only change text or colour (their example: a "Black Friday" banner and a "Christmas" banner) are valid but not meaningful variation. Explaining the variation strategy in the demo counts in your favour.
- **Repeatable, not hard-coded.** Any manual change to an output must be disclosed with the reason, without weakening validity (hence `MANUAL_FIXES.md`).
- **Validation evidence must prove the task is solvable and the tests work**: the original repository passes, the reference passes, and removing the feature makes the feature tests fail.
- **AI-generated reference code is allowed**, but you must prove it works. How you verify it is up to you, which is where the gauntlet earns marks.
- **Reference points they named:** SWE-bench (tasks from real GitHub issues), SWE-bench Verified (about 500 tasks checked by people because of contamination and quality problems) and LiveCodeBench (continuously adds fresh problems so models can't have seen them in training). Our positioning: TaskForge automates the checking that SWE-bench Verified did by hand, and produces fresh, never-upstream features the way LiveCodeBench keeps problems fresh. `docs/TECHNICAL.md`, the deck and the demo use this framing.
- **They mentioned bug fixes** as possible tasks in the talk, but the later written guide puts bug fixes **out of scope**. We follow the guide: feature tasks only.
- **Submission form:** prototype brief, technologies used, public GitHub link, demo video link, and the deck in the **mandatory organiser template** (from the submission tab or Resources). Any other template is not accepted.

**What we submit:**

1. **Runnable source code**: a clean public GitHub repository with complete setup and run instructions.
2. **Sample outputs**: the 5 click task packages, each tagged to its starting commit.
3. **Validation evidence**: test logs, Harbor results, run metrics, failure cases, mutation-testing results, and any manual fixes (target: none).
4. **Technical explanation** (`docs/TECHNICAL.md`): design decisions, assumptions, reused components, model choices, the variation strategy, and every declared tool and model.
5. **Walkthrough demo video**: the pipeline running end to end (5 minutes or less).
6. **Idea deck**: the organiser's PowerPoint template, filled in.

**Judging weights** (from the event page): Working Implementation 25%, Accuracy & Validation 25%, Meaningful Variation 20%, Originality & Engineering 15%, Practical Impact & Clarity 15%. The participant guide adds that judges run submissions in a standard Docker environment and that **a reliable automated pipeline counts for more than hand-corrected output**.

## Instructions for the Claude Code session

This file is the single source of truth. Starting from an empty repository, build the whole application unattended, following every rule in this section and in the Git workflow (Build phases section).

**1. Bootstrap (first session only).** The repo is empty, so the very first commit goes straight to `main`. It contains only:

- `SPEC.md`: this file, unchanged.
- `CLAUDE.md`: the working rules copied from this section and the Git workflow, so every later session follows them: one functionality per branch, PR, local merge, at most one open branch; author and committer `Sandeep Sakilam <sakilamsandeep@gmail.com>`; no mention of Claude or Claude Code in any commit title or message, PR title or PR description; `make check` must pass, and `make reproduce` and `make validate` must keep working with no keys.
- `PROGRESS.md`: the Functionality backlog below as a checklist, plus a "Current" line naming the branch in progress.
- `DECISIONS.md`: an empty decision log.
- `MANUAL_FIXES.md`: an empty log with the rule "No hand edits to generated tasks. If one happens, record it here with the reason and the pipeline change that removes the need for it."
- `docs/organizer/`: the organiser files attached to the session (participant guide `.docx`, idea deck template `.pptx`, and any example task or task interface), unchanged.
- `.gitignore`, `.env.example`, and a short `README.md`.

After that commit, everything follows the Git workflow.

**2. Start of every session.** Read `CLAUDE.md`, `SPEC.md` and `PROGRESS.md`, and check for open branches and PRs. If a functionality is in progress or waiting to merge, finish and merge it before anything new. Then take the next unchecked backlog item.

**3. Don't stop to ask.** When something is unclear, pick the option most consistent with the design principles and the organiser rules, write one line in `DECISIONS.md` (date, question, choice, reason), and carry on. Stop only before an action that can't be undone outside the repo, such as spending money beyond the model budget or publishing anything outside this repository.

**4. Organiser material wins on format.** If `docs/organizer/` contains an example task, a task template or a "task interface", match its file names, `task.toml` keys and test-runner contract exactly, and log every difference from this spec in `DECISIONS.md`. Where this spec and the participant guide disagree, the guide wins.

**5. Harbor facts are checked, not assumed.** Harbor's details (where `solution/` and `tests/` are mounted in the container, `task.toml` keys, reward file location, network settings) must be confirmed against the installed `harbor==0.25.*`: its `harbor tasks init` output, its bundled examples or its source. Record the confirmed facts in `docs/HARBOR_NOTES.md` and the decision in `DECISIONS.md`. Facts in this spec come from Harbor's public docs (reward written to `/logs/verifier/reward.txt`, tests uploaded to `/tests/`, `solution/solve.sh` run by the oracle agent) and may differ in detail from 0.25.

**6. Model access and budget.** The pipeline's model layer (F04) supports three backends, chosen by `TASKFORGE_MODEL_BACKEND`:

- `anthropic`: the Anthropic Messages API, using the key in `TASKFORGE_LLM_API_KEY`. The SDK client is given this key explicitly; the code never reads or sets `ANTHROPIC_API_KEY`, so it can't clash with the coding session's own variable.
- `cli`: a headless coding-agent CLI already logged in on the machine, called as a subprocess. Use it only if it is installed and authenticated.
- `replay`: recorded responses only, with no network. This is the default when no credentials are present, and it is what tests and judges use.

Real model calls are allowed **only through the pipeline's model layer**, and only within `TASKFORGE_BUDGET_USD` (default 30). A cost tracker stops the run cleanly when the budget is reached. If no backend with credentials is available, build everything against mocks and replay fixtures, mark the real generation run (F14 and F15) as blocked in `PROGRESS.md`, and continue with the items that don't need it.

**7. Secrets.** Never commit secrets. Every key is listed in `.env.example` with a comment saying where to get it. No key is needed for `make check`, `make reproduce` or `make validate`.

**8. Definition of done** for each functionality:

- code and tests written;
- the local quality gate passes (`make check`: ruff lint, ruff format check, mypy (strict on `taskforge/`), pytest without Docker);
- `make e2e` passes for anything that touches Docker or Harbor (needs Docker running);
- docs updated where relevant;
- `PROGRESS.md` ticked in the same PR;
- PR opened, merged locally into `main`, pushed, local branch deleted.

**9. Judge path is sacred.** After every merge from F09 onwards, a fresh clone with no `.env` must pass `make reproduce` and `make validate` for every task committed so far. A change that breaks this is not done.

**Cloud session environment notes:**

- **Opening PRs:** `gh pr` commands are blocked in cloud sessions. Open PRs with the built-in GitHub tools or with `gh api repos/{owner}/{repo}/pulls` (REST).
- **Docker** is pre-installed but may not be running. Start it when needed (`service docker start`, or `dockerd` in the background) and confirm with `docker info`.
- **Command time limits:** keep long commands (full pipeline runs, image builds, mutation runs) under 10 minutes, or run them in the background and poll their log files.
- **Network:** package installs and GitHub are available. Generated task tests must still pass with networking off.

**10. Tasks only Sandeep can do.** Keep these listed in `README.md` under "What Sandeep must provide". Build everything else with mocks meanwhile.

- Model access for the real run: an Anthropic API key from the event's credits, set as `TASKFORGE_LLM_API_KEY` in the session environment, or a logged-in coding-agent CLI.
- Registering on Hack2skill and creating the team before 6 Dec, 11:59 PM IST.
- Keeping the GitHub repo public, allowing direct pushes to `main`, turning off the email-privacy push block, and verifying the email on the account.
- Running `make validate` once on his own machine with Docker Desktop, as a judge would.
- Recording and uploading the demo video, completing the idea deck in PowerPoint, and making the submission on the Participant Dashboard.

### Functionality backlog

Build in this order, one row per branch. IDs go in branch names and PR titles. **F01 to F17 are the submission build** and must be merged by **6 Dec 2026, 6:00 PM IST**. If time runs short, keep the order but make sure F14 (the real click run), F16 (acceptance) and F17 (submission pack) are merged before polishing anything else. F15 (zod) is the only submission item that may be skipped: if it isn't merged by 6 Dec, 2:00 PM IST, move it after F17 and log that in `DECISIONS.md`. F18 onwards is for the finale.

| ID | Functionality | Branch |
| --- | --- | --- |
| F01 | Repo layout, `taskforge` Python package and CLI skeleton (built with click), Makefile quality gate, GitHub Actions CI, pipeline Dockerfile and `docker-compose.yml` (Docker socket mounted, repo at the same absolute path) | feat/f01-foundation |
| F02 | Repository profile format and schema, click profile, intake: clone at the base commit, build the environment image, run the full suite 3 times, baseline test record, flaky-test filter | feat/f02-intake |
| F03 | Capability map: public API inventory from the AST, extension points, test-to-module map from coverage, style notes | feat/f03-capability-map |
| F04 | Model layer: backend interface, `anthropic`, `cli`, `replay` and `mock` backends, content-addressed record and replay cache, structured output with schema validation and retries, cost and token tracker with budget stop | feat/f04-model-layer |
| F05 | Ideation and variation planner: feature families, candidate generation, static novelty and scope filters, behaviour fingerprints, diversity selection of 5 from at least 12 candidates | feat/f05-ideation |
| F06 | Feature spec model and `instruction.md` renderer (numbered requirements, examples, exact messages, public API surface, out of scope) | feat/f06-feature-spec |
| F07 | Implementer: tool-using agent loop in a scratch worktree, guard rails (no test edits, no new dependencies), solution patch with source, docs and changelog | feat/f07-implementer |
| F08 | Blind test writer: feature tests from the spec only, requirement tags, `fail_to_pass.json`, `pass_to_pass.json`, `test.sh` and the grader | feat/f08-test-writer |
| F09 | Harbor packager: task folder, environment Dockerfile, `task.toml`, `solve.sh`; `make validate` | feat/f09-packager |
| F10 | Validation gauntlet part 1: nop and oracle through Harbor, per-test expectations, repeat runs, tamper check, network-off check, reconciliation loop between implementer and test writer | feat/f10-gauntlet-core |
| F11 | Validation gauntlet part 2: mutation testing on the patch's own lines and mutation-guided test strengthening | feat/f11-mutation |
| F12 | Validation gauntlet part 3: decoy (plausible-but-wrong) implementations, requirement traceability, public-API and leak checks, upstream-absence check | feat/f12-adversarial |
| F13 | Variation proof and report: similarity matrix, funnel, cost and time per task, static HTML report and `EVIDENCE.md` | feat/f13-report |
| F14 | The real run: generate the 5 click tasks, commit the packages, evidence and replay cache; `make reproduce` | feat/f14-click-run |
| F15 | Reusability proof: zod profile (TypeScript, pnpm, vitest), language adapters for the test runner and mutation, and 2 validated zod tasks from the same pipeline with no pipeline code specific to zod | feat/f15-zod-profile |
| F16 | Acceptance suite and fresh-clone judge check script | feat/f16-acceptance |
| F17 | Submission pack: judge quickstart in README, `docs/TECHNICAL.md`, demo video script, idea deck text and deck-filling script | feat/f17-submission-pack |
| F18 | Difficulty calibration: run real coding agents through Harbor on each task (k=3), solve rates, failure triage | feat/f18-calibration |
| F19 | Scale run: 20+ click tasks, yield and cost statistics, second independent run to show repeatability | feat/f19-scale-run |
| F20 | jsoncpp profile (C++, CMake, ctest) and 2+ tasks | feat/f20-jsoncpp-profile |
| F21 | Issue-grounded ideation: optional snapshot of open upstream feature requests as inspiration, with the upstream-absence check still enforced | feat/f21-issue-grounding |
| F22 | Finale polish: report UI improvements, live-demo mode, slides for the 20 Dec presentation | feat/f22-finale |

## Users and roles

| Role | Who | What they do |
| --- | --- | --- |
| Benchmark builder | An AI lab or evaluation team (Innodata's customers) | Points TaskForge at a repository and gets verified tasks plus evidence |
| Judge | Hackathon evaluator | Clones the repo, runs `make reproduce` and `make validate` with Docker only, reads the report |
| Evaluated AI system | A coding agent run by Harbor | Sees only `instruction.md` and the repository at the base commit |
| Maintainer of TaskForge | Sandeep | Adds repository profiles, tunes feature families, runs the factory with model credits |

## End-to-end pipeline

One command runs everything: `taskforge run --profile profiles/click.yaml --count 5 --run-id <id>`. Each stage writes its output to `runs/<run-id>/<stage>/` so any stage can be re-run, inspected or replayed.

1. **Intake.** Clone the repository, check out the base commit, and confirm the hash. Build the task environment image. Run the full existing test suite 3 times. Tests that pass every time become the regression set. Tests whose result changes between runs are marked flaky and excluded, with the reason logged. If the suite fails at the base commit, stop with a clear error.
2. **Capability map.** Build a structured, model-readable map of the repository: public modules, classes, functions and their signatures (from the AST); extension points such as parameter-type base classes, decorators, context hooks, formatting and completion classes; which test files exercise which source modules (from a coverage run with per-test contexts); and style notes from the profile (naming, docstring style, how errors are raised, how the changelog is written). The map is what the model reasons over. It never gets the whole repository dumped into a prompt.
3. **Ideation.** Generate at least 12 candidate features, spread across the profile's feature families and change kinds (see Variation strategy). Each candidate is a short structured card: title, user story, family, change kind, public API surface, files likely touched, and why a maintainer would accept it.
4. **Filtering.** Drop candidates that are bug fixes, need new dependencies, need network access or credentials, touch security in a forbidden way, are too small (a one-line change) or too large (more than about 400 changed source lines expected), or already exist (static check: search the base commit and the latest upstream `main` for the proposed public names and behaviour). Every drop is logged with its reason.
5. **Selection.** Compute a behaviour fingerprint for each remaining candidate and choose the set of 5 that maximises diversity (see Variation strategy). Keep the next best candidates as reserves, in case a selected task fails the gauntlet.
6. **Feature spec.** For each selected candidate, write a structured feature spec (see Feature spec and instruction.md), then render `instruction.md` from it.
7. **Reference implementation.** The implementer agent works in a scratch git worktree at the base commit, with the spec as its only brief. It can read files, search, edit and run the existing tests inside the task environment container. It produces a patch covering source, docs and a changelog entry. Guard rails reject a patch that edits existing tests, adds dependencies, or changes build or test configuration.
8. **Hidden tests.** The test writer gets the feature spec and the capability map, never the implementation. It writes pytest tests in the project's style, each tagged with the requirement IDs it checks. Its output is the feature test file, `fail_to_pass.json` and `pass_to_pass.json` (the whole regression set).
9. **Reconciliation.** Run the feature tests against the reference implementation. When a test fails, a reviewer call compares the failing assertion, the implementation and the spec, and decides which side is wrong. The wrong side is regenerated with the reason (at most 3 rounds). If the spec itself is ambiguous, the spec is clarified and both sides are rechecked. A task that can't be reconciled is rejected and a reserve takes its place.
10. **Packaging.** Write the Harbor task folder (see Task package).
11. **Validation gauntlet.** Run every gate (see Validation gauntlet). A task that fails a required gate goes back to the stage that caused it, once, and is rejected if it fails again.
12. **Report.** Write `runs/<run-id>/report/index.html` and `EVIDENCE.md`, and copy accepted tasks to `tasks/<repo>-<tag>/`.

## Variation strategy

Variation is planned before generation and measured after it.

**Feature families** (from the click profile; the model may propose others inside a family):

| Family | Examples of the kind of change |
| --- | --- |
| Option and argument semantics | Rules between parameters, new parameter behaviours |
| Parameter types and conversion | A new built-in type, a new option on an existing type |
| Validation and error reporting | Richer error messages, suggestions, aggregated errors |
| Help and usage output | New help layout features, grouping, extra metadata in help |
| Context, callbacks and lifecycle | New hooks, new context settings, resource handling |
| Defaults and value sources | Environment variables, default maps, value-source reporting |
| Command groups and dispatch | Aliases, chaining behaviour, lookup rules |
| Shell completion | New completion behaviour for types or shells |
| Testing utilities | New `CliRunner` capabilities and result inspection |
| Terminal UI | Prompts, confirmation, progress and styling helpers |

**Change kinds:** a new parameter on an existing public API; a new public class or type; a new decorator or helper function; an opt-in behaviour change behind a flag or setting; a new interaction between two existing components.

**Behaviour fingerprint** for each task: family, change kind, the public names it adds or changes, the source files it touches, the existing test modules most related to it, and the kinds of assertions its tests make (output text, exception type and message, return value, side effect, interaction between two parameters).

**Selection rule:** the 5 tasks come from 5 different families, and use at least 4 different change kinds. Any two tasks must have a touched-file Jaccard similarity of at most 0.5, and must share no new public name. A pairwise model judgement asks "Is task B a reworded or renamed version of task A?" for every pair, and any "yes" is rejected.

**Proof in the report:** a 5×5 similarity matrix (files, public names, test modules, requirement wording), the family and change-kind grid, and a one-line "how this differs" note for each pair.

## Feature spec and instruction.md

The feature spec is a pydantic model saved as `spec.json` in the run folder (not in the task package):

- `id`, `title`, `family`, `change_kind`, `summary` and `motivation` (the user's problem, in 2 or 3 sentences);
- `public_api`: every new or changed public name with its exact signature and where it is importable from;
- `requirements`: numbered `R1…Rn`, each one testable sentence, with input and expected result. Exact output text or error messages are given wherever a test will check them;
- `examples`: short command-line or Python usage examples with their exact expected output;
- `edge_cases`: what happens with empty, missing, conflicting or invalid input;
- `out_of_scope`: what must not change, and what the task does not ask for;
- `compatibility`: existing behaviour that must stay the same.

`instruction.md` reads like a well-written GitHub issue or product ticket. It has a title, the motivation, the required behaviour as numbered requirements, examples, the public API, edge cases and out of scope. It must not contain implementation hints beyond the public API, file paths of where to implement (unless the public import path requires it), test code, or anything from the reference patch. It says that existing behaviour and tests must keep working.

## Task package (Harbor)

Each accepted task is written to `tasks/click-8.5.1/<task-slug>/`:

```text
<task-slug>/
  instruction.md
  task.toml
  environment/
    Dockerfile
  solution/
    solve.sh               applies solution.patch with git apply
    solution.patch         source + docs + changelog
  tests/
    test.sh                restores originals, adds feature tests, runs pytest, grades
    grade.py               reward rule from the organiser guide
    test_feature.py        hidden feature tests (fail-to-pass)
    fail_to_pass.json      pytest node IDs of the feature tests
    pass_to_pass.json      pytest node IDs of the regression set
  evidence/                validation logs and gate results for this task (not used by Harbor)
```

**Environment Dockerfile:** a pinned Python slim image (tag and digest recorded), `git`, the repository cloned and checked out at the full base commit hash, installed with `pip install -e .`, and pytest pinned to the version in the repository's `uv.lock`. The repository lives at a fixed working directory (for example `/app`), with its `.git` kept so tests can restore files. Nothing from `solution/` or `tests/` is copied into the image.

**`test.sh` contract:**

1. Restore every pre-existing test and test-configuration file to the base commit (`git checkout <base_commit> -- tests/` plus any root `conftest.py`), and remove untracked files under `tests/`, so an agent can't pass by editing or adding tests.
2. Copy the hidden feature test file into the repository's tests folder.
3. Run pytest once over the regression set and the feature tests with explicit options (fixed `addopts`, no cache, JUnit XML output), so config changes by the agent can't change what runs.
4. `grade.py` reads the JUnit XML with `fail_to_pass.json` and `pass_to_pass.json`. A listed test that didn't run counts as failed. It writes the reward to `/logs/verifier/reward.txt` using the organiser's rule, and writes details (per-test results, counts) next to it as JSON.
5. Exit cleanly in every case. A crash in grading must never look like a pass.

**`task.toml`:** Harbor's schema as confirmed in `docs/HARBOR_NOTES.md`, with: task name `click-<slug>`, description, keywords (family, change kind), authors; metadata `repo = "https://github.com/pallets/click"`, `base_commit` (40 characters), `base_tag = "8.5.1"`, `license = "BSD-3-Clause"` (click's licence), `generator = "taskforge <version>"`, `run_id`, `family`, `change_kind`, `difficulty` (from F18 when available), counts of feature and regression tests; sensible verifier and agent timeouts; resource limits.

## Validation gauntlet

Every gate writes a JSON result and its logs to `evidence/`. Required gates must pass for a task to ship. Diagnostic gates are reported but don't block.

| Gate | What it proves | How | Required |
| --- | --- | --- | --- |
| G1 Build | The environment builds at the recorded commit | Build the image and check that `git rev-parse HEAD` in the container equals `base_commit` | Yes |
| G2 Baseline | The task isn't already solved, and nothing is broken at the start | `harbor run … -a nop …`; reward must be 0.0; every fail-to-pass test failed and every pass-to-pass test passed | Yes |
| G3 Oracle | The reference solution solves it | `harbor run … -a oracle …`; reward must be 1.0 | Yes |
| G4 Repeatability | No flaky tests | Oracle 3 times and nop 2 times, all with identical per-test results | Yes |
| G5 Fail for the right reason | Feature tests fail because the feature is missing, not because the test file is broken | At baseline the test file imports and collects; each feature test fails individually (missing name or wrong behaviour), with no collection error | Yes |
| G6 Tamper check | Editing tests can't fake a pass | Apply a "cheat" patch that deletes or edits the feature test and an existing test; the grader still restores them and gives less than 1.0 | Yes |
| G7 Network off | Tests need no network | Run the oracle test pass with networking disabled; reward still 1.0 | Yes |
| G8 Mutation testing | Tests catch broken implementations | Mutate only the source lines added or changed by the solution patch (flip comparisons, swap boolean operators, change constants and boundaries, negate conditions, delete statements, drop raises, return None); run the feature tests on each mutant (at most 40 per task). Mutation score must be at least 0.8. Surviving mutants go back to the test writer once, as concrete hints | Yes |
| G9 Decoys | Tests catch plausible wrong solutions | The model writes 3 plausible but wrong implementations, each misreading or skipping one named requirement. Each must score below 1.0, and must fail at least one test tagged with the skipped requirement | Yes |
| G10 Traceability | Tests check only what the instruction states, and every requirement is checked | Every feature test has requirement tags; every requirement has at least one test; every public name the tests use either exists at the base commit or appears in `instruction.md` | Yes |
| G11 Leak check | The instruction gives nothing away | `instruction.md` shares no long line or code block with the patch or tests (n-gram overlap check), and mentions no test names | Yes |
| G12 Upstream absence | The feature is new | Build the latest upstream `main` (hash recorded) and run the feature tests there; reject if half or more pass, and flag if any pass | Yes |
| G13 Scope | The patch looks like a real feature PR | The patch touches only source, docs and changelog; adds no dependency; stays within size limits; passes the project's own lint config | Yes |
| G14 Independent solve | The instruction is clear enough to solve | A fresh model attempt implements from `instruction.md` alone and is graded. Failures are triaged as "spec gap" (fix the spec and loop back) or "genuinely hard" (keep, and record it). Skipped with a note when no model budget is left | Diagnostic |

**Funnel:** the report shows how many candidates entered each stage, how many survived each gate, and why each one was dropped. A visible rejection rate is evidence that the gates are real.

## Repeatability and the judge path

- **Run manifest** (`runs/<run-id>/manifest.json`): TaskForge version and git commit, profile hash, base commit, upstream commit used for G12, Docker image digests, Harbor version, model names and parameters, random seed, start and end times, cost, and token counts.
- **Record and replay:** every model request is stored in `cache/llm/<sha256 of normalised request>.json`, with the response, model and cost. In `replay` mode, a request that isn't in the cache is an error, never a silent live call. The cache for the submitted run is committed to the repository.
- **`make reproduce`** (no keys, no Docker needed for the generation stages): replays the committed run and confirms that the regenerated task folders are byte-identical to `tasks/`. Steps that need Docker (intake, gates) read their recorded results unless `--revalidate` is passed.
- **`make validate`** (Docker and Harbor only): runs the organiser's exact nop and oracle commands on every committed task, and prints a pass or fail table with the rewards.
- **`make demo`**: a short end-to-end run on one task in replay mode, used in the video.
- **Two ways to run:** directly on the host (Python 3.12 with `uv` or `pip`), or `docker compose run taskforge …`. The container mounts the host Docker socket and mounts the repository at the same absolute path inside the container, so Harbor's bind mounts still resolve. Both are documented in the README.

## Model use

- The model **plans, writes and reviews**. It never grades. Every pass or fail decision comes from running tests in Docker.
- Each model role has its own prompt template in `taskforge/prompts/` and its own structured output schema: ideation, spec writer, implementer, test writer, reviewer (reconciliation), decoy writer, duplicate judge and independent solver.
- **The implementer and the test writer must stay blind to each other.** This is enforced in code: the test writer's context builder can't access the implementation, and a unit test checks that.
- Model names, temperature and limits are settings with documented defaults. The strongest available model is used for the spec, implementer and test writer, and a cheaper one for filtering and duplicate judgements. Check the provider's current docs and model names when writing the real backend, and log the chosen values in `DECISIONS.md`.
- Prompts include the capability map excerpt and the profile's style notes, never whole files beyond what the agent reads through its tools.

## Repository profile

One YAML file per repository in `profiles/`, validated against a JSON schema. Fields:

- `name`, `repo_url`, `base_ref`, `base_commit`, `license`, `language`;
- `environment`: base image, system packages, install commands, working directory;
- `test`: the command to run the whole suite, the test-ID format, how to produce a JUnit report, the folder for new feature tests, and files to restore before grading;
- `source_globs`, `docs_globs`, `changelog_file`, and `forbidden_paths` (build config, CI, existing tests);
- `style_notes`;
- `feature_families` and `change_kinds`;
- `mutation`: which mutation operators apply to this language.

The click profile is complete in F02. The zod profile comes in F15 (before submission, because the organisers stress that the factory must be reusable across repositories) and jsoncpp in F20. zod tasks go to `tasks/zod-<tag>/` with the same structure, their own pinned release commit, and a `task.toml` licence of MIT (zod's licence). Adding a repository means adding a profile and, for a new language, a test-runner and mutation adapter.

## System architecture

```mermaid
flowchart TD
  P["Repository profile (YAML)"] --> I["Intake: clone at base commit, build image, baseline x3"]
  I --> CM["Capability map: API, extension points, test map"]
  CM --> ID["Ideation: 12+ candidates across families"]
  ID --> F["Filters: scope, novelty, size"]
  F --> S["Diversity selection: 5 tasks + reserves"]
  S --> SP["Feature spec -> instruction.md"]
  SP --> IM["Implementer agent -> solution.patch"]
  SP --> TW["Blind test writer -> feature tests"]
  IM --> RC["Reconciliation (spec decides)"]
  TW --> RC
  RC --> PK["Harbor packager"]
  PK --> G["Validation gauntlet G1-G14 (Docker + Harbor)"]
  G -->|pass| OUT["tasks/ + evidence/ + report"]
  G -->|fail| RJ["Rejected with reason -> reserve"]
  ML["Model layer: anthropic | cli | replay, cache, budget"] -.-> ID
  ML -.-> SP
  ML -.-> IM
  ML -.-> TW
  ML -.-> RC
```

## Tech stack

| Layer | Choice | Why |
| --- | --- | --- |
| Language | Python 3.12 | The suggested pipeline language; matches click; strong tooling for AST, Docker and subprocess work |
| CLI | click | Dogfoods the target repository and shows we understand its conventions |
| Data models | pydantic v2 | Structured model outputs validated against schemas, with clear errors |
| Model access | `anthropic` SDK; subprocess for the CLI backend; our own replay cache | One interface, three backends; replay makes runs reproducible with no keys |
| Task runner | Harbor 0.25.x | Required by the organisers; the same commands judges run |
| Containers | Docker; `docker` Python SDK or subprocess | Harbor needs Docker; intake and mutation runs reuse the same images |
| Patches | `git` (worktrees, diff, apply), `unidiff` | Real git patches, exactly what `solve.sh` applies |
| Static analysis | Python `ast`, `coverage` (per-test contexts, in an analysis image only) | Capability map and test-to-module map without changing the task image |
| Mutation | Our own mutators limited to the patch's changed lines: an AST mutator for Python, and a token-level mutator (operators, literals, conditions) for TypeScript and C++ | Fast, focused on the new feature, no heavy dependency, works across languages |
| Templates | Jinja2 | `instruction.md`, Dockerfile, `test.sh`, report |
| Report | Static HTML plus Markdown | Opens anywhere, no server needed |
| Quality | ruff, mypy, pytest | Lint, types and unit tests for the pipeline itself |
| CI | GitHub Actions running `make check`, plus a Docker job running `make validate` | Shows the pipeline and the tasks are tested |

## Testing the pipeline itself

- **Unit tests** (no Docker, no network): profile validation, capability-map extraction on a small fixture repository in `tests/fixtures/minirepo/` (a tiny Python package with its own pytest suite), fingerprints and diversity selection, spec rendering, the grader's reward rule (every branch, including missing tests and crashes), the mutation operators, the leak check, the traceability check, the replay cache, the budget stop, and the implementer/test-writer isolation.
- **Pipeline e2e tests** (marked `docker`, run by `make e2e`): the full pipeline on the fixture repository with the `mock` backend, which returns canned specs, patches and tests (including deliberately bad ones), so every gate is seen both passing and failing.
- **Judge check** (`scripts/check_fresh_clone.sh`): clone the repository into a temporary folder with no `.env`, then run `make reproduce` and `make validate`, and print a summary.

## Repository layout

```text
taskforge/
  cli.py               taskforge run | intake | ideate | build | validate | report | reproduce
  config.py            settings, backend selection, budget
  profile.py           profile model and schema
  intake.py            clone, image build, baseline, flaky filter
  capability_map.py    AST inventory, extension points, coverage map
  models/              backend interface, anthropic.py, cli_agent.py, replay.py, mock.py, cache.py, cost.py
  prompts/             one template per model role
  ideation.py          candidates, filters, fingerprints, selection
  spec.py              feature spec model, instruction renderer
  implementer.py       agent loop and guard rails
  testwriter.py        blind test writer
  reconcile.py         reviewer loop
  package.py           Harbor task writer
  harbor.py            Harbor command wrapper and result parsing
  gates/               g01_build.py … g14_solve.py
  mutation.py          AST mutator
  variation.py         similarity matrix and duplicate judge
  report.py            HTML and Markdown report
  templates/           Dockerfile, test.sh, grade.py, solve.sh, instruction.md, report.html
profiles/click.yaml, profiles/schema.json
tasks/click-8.5.1/<slug>/            accepted task packages (sample outputs)
runs/<run-id>/                       manifest, stage outputs, report (submitted run committed)
cache/llm/                           recorded model calls for replay (submitted run committed)
tests/ (unit), tests/e2e/, tests/fixtures/minirepo/
scripts/check_fresh_clone.sh, scripts/fill_idea_deck.py
docs/TECHNICAL.md, docs/HARBOR_NOTES.md, docs/DEMO_SCRIPT.md, docs/IDEA_DECK.md, docs/organizer/
EVIDENCE.md, MANUAL_FIXES.md, DECISIONS.md, PROGRESS.md
Dockerfile, docker-compose.yml, Makefile, pyproject.toml, .env.example, README.md
```

## Acceptance checks ("Done when")

`make e2e` and `scripts/check_fresh_clone.sh` prove these before the submission cut:

1. On a fresh clone with no `.env`, `make reproduce` regenerates all 5 click task folders byte-identically from the committed replay cache.
2. On a fresh clone with Docker only, `make validate` runs the organiser's exact `harbor run … -a nop …` and `-a oracle …` commands on all 5 tasks and gets 0.0 and 1.0 for every one.
3. Every shipped task passes gates G1 to G13, and its `evidence/` folder holds the logs.
4. The 5 tasks come from 5 different families and at least 4 change kinds; the similarity matrix shows no pair above the thresholds; the duplicate judge says "no" for every pair.
5. Mutation score is at least 0.8 for every task, and every decoy scores below 1.0.
6. Every task's `task.toml` has the full 40-character base commit `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`, and every environment image checks out exactly that commit.
7. On the fixture repository with the mock backend, a deliberately weak test file is rejected by G8, a leaky instruction by G11, a test-editing cheat patch by G6, and an already-existing feature by G12.
8. In replay mode, a request missing from the cache fails loudly; with the budget set to 0, a live run stops before its first model call.
9. The test writer's prompt builder can't reach the implementation (unit-tested).
10. `make check` passes, and CI is green on `main`.
11. The same `taskforge run` command, given `profiles/zod.yaml`, produces 2 zod tasks that pass G1 to G13, and `git diff` of `taskforge/` between the click and zod runs is empty (only the profile differs). If F15 was deferred, this check moves with it.

## Submission pack content

- **README judge quickstart** at the top: what TaskForge is in 3 lines, then the exact commands: `git clone …`, `make reproduce`, `make validate`, and where the report is. Then how to run a fresh generation with model credits.
- **`docs/TECHNICAL.md`**: problem and approach; pipeline stages; design decisions and assumptions; the variation strategy with the matrix; the validation gauntlet and why each gate exists; reused components (Harbor, click, zod, pytest, vitest, coverage and the rest); how TaskForge relates to SWE-bench, SWE-bench Verified and LiveCodeBench; model choices and roles; cost and time per task; known limits; and a **"Tools and models declared"** section listing every model used by the pipeline and every tool used to build TaskForge, including the AI coding assistant used during development, as the organiser rules require.
- **`EVIDENCE.md`**: a table of the 5 tasks with nop and oracle rewards, repeat-run results, mutation score, decoy scores, the upstream-absence result, links to logs, the funnel, and any failure cases with what was done about them.
- **`docs/DEMO_SCRIPT.md`**: a 5-minute script: the problem (30 s), the pipeline diagram (30 s), `make demo` running (90 s), one task opened up (instruction, hidden tests, patch) (60 s), the gauntlet catching a weak test and a decoy (45 s), `make validate` with rewards 0.0 and 1.0 (30 s), the report and the variation matrix (15 s).
- **`docs/IDEA_DECK.md`**: text for every slide of the organiser's idea template (team name, problem statement, idea, how it differs and its USP, features, process flow, wireframe of the report, architecture, technologies, cost, deliverables). `scripts/fill_idea_deck.py` writes that text into a copy of the template in `docs/organizer/` with python-pptx and adds the architecture diagram as an image, so only a final check is left for Sandeep.
- **Problem statement for the deck:** "Fresh, trustworthy coding tasks are the bottleneck in evaluating AI coding systems. Hand-made tasks are slow and often unsound: tests that pass wrong solutions, requirements that miss what the tests check, and 'new' features that already exist. TaskForge is a factory that turns a real repository into realistic feature-development tasks and proves each one is sound: it fails before and passes after, its tests catch broken and plausible-but-wrong code, it is new upstream, and it differs measurably from its siblings. Every task ships with machine-checkable evidence and can be regenerated byte-for-byte without API keys."

## Build phases for Claude Code

Each phase is split into single functionalities, built strictly one at a time under the Git workflow below. The hackathon form closes on 6 Dec 2026 at 11:59 PM IST, so F01 to F17 are the submission build and must be merged by 6 Dec, 6:00 PM IST. F18 onwards is for the finale.

**Git workflow (mandatory for every functionality):**

1. Start from an up-to-date `main` and create one feature branch for one functionality only (e.g., `feat/f08-test-writer`).
2. Implement the functionality with its tests on that branch. Nothing else goes on it.
3. Run the local quality gate (lint, type checks, tests), then open a PR to `main` with a description of what changed and how it was tested.
4. Merge the PR to `main` and delete the local branch. The cloud session's GitHub proxy refuses remote branch deletions, so the remote branch stays; Sandeep cleans those up on GitHub.
5. Only then start the next functionality. Never begin new work while a functionality is in progress, or while a finished one is waiting in an open, unmerged PR. At any moment there is at most one open feature branch.

**Commit identity (mandatory for every commit, including merge commits):** author and committer are both `Sandeep Sakilam <sakilamsandeep@gmail.com>`.

- Set it in the repo before the first commit: `git config user.name "Sandeep Sakilam"` and `git config user.email "sakilamsandeep@gmail.com"`.
- Check it on every PR with `git log --format='%an <%ae> | %cn <%ce>' main..HEAD`. Every line must show that name and email on both sides.
- **Merge locally, not with GitHub's merge button.** A merge done in GitHub's web UI or API records GitHub as the committer. Instead run `git checkout main && git merge --no-ff <branch>`, then `git push origin main`; GitHub marks the PR as merged automatically.

**No Claude in commits (mandatory):** no commit title or message may mention Claude. That means no "Co-Authored-By: Claude" trailer, no "Generated with Claude Code" line, no session links, and no mention of Claude anywhere in the text. Check before every push with `git log --format='%B' main..HEAD | grep -i claude`, which must return nothing. Merge commit messages follow the same rule. **PR titles and descriptions too:** no mention of Claude or Claude Code, and no "Generated with Claude Code" footer. Check the PR text before opening it and after any edit. When a commit concerns the model layer, describe it by role ("model backend", "Anthropic API backend", "agent CLI backend"). This rule covers commit and PR text only: `docs/TECHNICAL.md` must still declare every tool and model, as the organiser rules require.

1. **Phase 0: Foundation (F01–F04).** Repo, CLI, Docker, profiles and intake, capability map, model layer.
2. **Phase 1: Generation (F05–F09).** Ideation and selection, feature spec, implementer, blind test writer, Harbor packager. *After F09, `make validate` works on packaged tasks.*
3. **Phase 2: Proof (F10–F13).** The validation gauntlet, mutation testing, decoys and traceability, variation proof and report.
4. **Phase 3: Ship (F14–F17).** The real click run, the zod reusability proof, acceptance suite, submission pack. *Submission cut: record the demo video, fill the idea deck, submit.*
5. **Phase 4: Finale (F18–F22).** Difficulty calibration with real agents, scale run, jsoncpp profile, issue-grounded ideation, finale polish.

## Limits, open risks and what we will not claim

- **Model non-determinism.** Live runs with the same seed can differ, because model outputs aren't fully deterministic. Byte-identical reproduction is promised only in replay mode. Live repeatability is shown by yield statistics across runs (F19), not by identical output.
- **Mutation testing is a proxy.** Some surviving mutants are equivalent to the original and can't be killed. The threshold is 0.8, not 1.0, and surviving mutants are listed for inspection.
- **Upstream absence is checked against one upstream commit** (recorded in the manifest). A feature merged upstream later, or sitting in an open pull request, isn't covered.
- **Difficulty** is estimated only once real agents are run (F18). Before that, the report says "not yet calibrated" rather than guessing.
- **Harbor 0.25 details** are confirmed from the installed version and recorded in `docs/HARBOR_NOTES.md`. Where the organisers supply a task interface, it is followed exactly.
- **Judges' Docker environment** may differ (for example Docker-in-Docker). Both host and container ways of running are documented, and the container keeps host paths so bind mounts work.
- **Model credits** are limited by the event. The budget stop and the replay cache keep the submitted run reproducible even after credits run out.
