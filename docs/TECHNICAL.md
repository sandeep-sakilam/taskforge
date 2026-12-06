# TaskForge: technical explanation

TaskForge is a factory that turns a real open-source repository into realistic, verified
feature-development tasks for evaluating AI coding systems, packaged for Harbor 0.25. This
document covers the problem, the approach, every pipeline stage, the design decisions, how
variation is planned and measured, the validation gauntlet, reused components, model choices,
cost and time, known limits, and every tool and model used.

The design is specified in [`SPEC.md`](../SPEC.md); decisions taken while building are logged
one per line in [`DECISIONS.md`](../DECISIONS.md); Harbor facts confirmed from the installed
package are in [`HARBOR_NOTES.md`](HARBOR_NOTES.md); the evidence for the submitted click run
is in [`EVIDENCE.md`](../EVIDENCE.md), for the second click run in
[`EVIDENCE_CLICK_R4.md`](../EVIDENCE_CLICK_R4.md), and for the zod run in
[`EVIDENCE_ZOD.md`](../EVIDENCE_ZOD.md). Yield and cost across runs are in
[`STATS.md`](../STATS.md).

## 1. Problem and approach

Benchmarks for AI coding systems go stale and leak into training data, so fresh tasks are
always needed. Hand-written tasks are slow, and they are often quietly broken:

- the tests pass a wrong solution;
- the requirement leaves out something the tests check;
- the "new" feature already exists.

A factory is only useful if it can **prove each task is sound without a human reading every
line**.

TaskForge's answer has three parts:

1. **Requirement first, two blind builders.** A structured feature spec is written first. The
   reference implementation and the hidden tests are then written from that spec alone, by
   separate model calls that never see each other's output. Where they disagree, a reviewer
   decides from the spec, so the tests can't simply mirror one implementation.
2. **A validation gauntlet** of 13 required gates (G1–G13). Each gate runs real tests in
   Docker and writes machine-checkable evidence next to the task. The model plans, writes and
   reviews; it never grades.
3. **Record and replay.** Every model request and every container run is recorded.
   - `make reproduce` regenerates the committed tasks byte for byte with no API key.
   - `make validate` re-runs the organisers' Harbor commands with only Docker.

## 2. Pipeline stages

One command runs everything:

```bash
taskforge run --profile profiles/click.yaml --run-id <id> --count 5
```

Each stage writes to `runs/<run-id>/<stage>/` and is resumable.

![TaskForge architecture](architecture.png)

The diagram is drawn by `scripts/draw_architecture.py`.

| # | Stage | Module | What it does |
| --- | --- | --- | --- |
| 1 | Intake | `intake.py` | Clone at the pinned base commit and confirm the hash. Build the task image. Run the full suite 3 times: stable passes become the regression set; flaky tests are excluded with a reason. Stop if the suite fails at base. |
| 2 | Capability map | `capability_map.py` | AST inventory of the public API with signatures, extension points, a test-to-module map from a per-test-context coverage run, and the profile's style notes. The model reasons over this map, never over a dumped repository. |
| 3 | Ideation | `ideation.py` | 16 candidate feature cards, spread across the profile's feature families and change kinds. |
| 4 | Filtering | `ideation.py` | Drop bug fixes, new dependencies, network or credential needs, too-small or too-large changes, and features whose public names already exist at base or upstream. Every drop is logged. |
| 5 | Selection | `ideation.py` | Behaviour fingerprints plus a greedy diversity selection under hard rules; the remaining cards are reserves. |
| 6 | Feature spec | `spec.py` | Structured spec (requirements R1…Rn, public API, examples, out of scope); `instruction.md` is rendered from it. |
| 7 | Reference implementation | `implementer.py`, `agent.py` | Agent loop in a scratch worktree with read, search, edit and run-tests tools inside the task container. Guard rails reject edits to tests, dependencies or build config. |
| 8 | Hidden tests | `testwriter.py` | Blind test writer: spec plus capability map only, never the implementation (enforced and unit-tested). Every test is tagged with requirement IDs. |
| 9 | Reconciliation | `reconcile.py` | Failing tests go to a reviewer, which decides from the spec whether the implementation, the tests or the spec is wrong. The wrong side is regenerated; at most 3 rounds. |
| 10 | Packaging | `package.py` | Writes the Harbor task folder: `instruction.md`, `task.toml`, `environment/Dockerfile`, `solution/`, `tests/` (`test.sh`, `grade.py`, `fail_to_pass.json`, `pass_to_pass.json`). |
| 11 | Gauntlet | `gates.py`, `mutation.py`, `adversarial.py` | G1–G13 (section 5). A failing task goes back once to the stage that caused it. If it fails again it is rejected and a reserve takes its place. |
| 12 | Report | `report.py`, `variation.py` | `runs/<id>/report/index.html`, `EVIDENCE.md`, the manifest, and accepted tasks copied to `tasks/<repo>-<tag>/`. |

Everything repository-specific lives in a profile (`profiles/click.yaml`, validated by
`profiles/schema.json`):

- build and test commands, test-ID format and test runner;
- source, test, docs and changelog paths;
- style notes;
- feature families;
- mutation operators;
- size limits.

The pipeline code has no click-specific branch.

## 3. Design decisions and assumptions

The full list, with dates and reasons, is in `DECISIONS.md`. The main ones:

- **Fail closed.** A task that fails any required gate is never shipped "mostly working"; the
  report shows the funnel and every rejection reason.
- **The verifier owns the tests.** `test.sh` restores every pre-existing test and test-config
  file to the base commit, deletes untracked files there and a root `conftest.py`, copies in
  the hidden tests, and runs pytest once with a fixed config. Editing tests can't fake a pass
  (proved by G6).
- **The organiser reward rule, exactly.** `grade.py` gives:
  - 0.0 if any regression test fails;
  - 1.0 if every feature test passes;
  - otherwise the share of feature tests that pass.

  Missing or crashed tests count as failures.
- **Pinned everything.**
  - The base image by digest and the base commit by full hash (checked inside the image).
  - The tools installed in the image are pinned.
  - The upstream head used for G12 is recorded in the manifest.
- **Replay is exact.**
  - Requests are normalised and hashed.
  - Cached responses are stored with sorted keys and gzipped deterministically.
  - Text derived from model output (such as validation errors) is made independent of key
    order, so a replay sees exactly the conversation the live run had.
  - A request missing from the cache in replay mode fails loudly; it never makes a silent live
    call.
- **Budget stop.** The cost ledger is summed across every run. With the budget reached (or set
  to 0), a live run stops before its next model call.
- **Languages behind one interface.** Everything language-specific lives in
  `taskforge/languages/` (Python, TypeScript and C++):
  - parsing test files and their requirement tags;
  - the public names tests use (G10);
  - mutation operators (G8) and syntax checks;
  - the repository's own lint (G13);
  - the tamper attempt (G6);
  - prompt wording.

  The profile picks the language. Adding zod needed this layer (TypeScript and vitest) and two
  repository-agnostic gate fixes the zod run exposed (G10 base names, G12 upstream fallback).
  One commit of `taskforge/` produces both repositories' tasks: `make reproduce` regenerates
  the 5 click tasks and the 2 zod tasks byte for byte from it, and only the profile differs.

  jsoncpp (F20) added the C++ layer and a ctest adapter; the gates stay the same, with one
  C++ form of G5:
  - jsoncpp's test executable runs all of its cases in one process. The ctest adapter's
    fixed runner lists each executable's cases and registers each as its own ctest test
    (`<test file>::<Fixture>/<name>`), so fail-to-pass and pass-to-pass are per test case.
    It rewrites ctest's JUnit report into the form the existing grader reads, so `grade.py`
    stays identical in every task.
  - The hidden tests use jsoncpp's own JsonTest macros
    (`JSONTEST_FIXTURE_LOCAL(FeatureTest, R1_name)`). The runner compiles them into their own
    executable, with a force-included header and a TaskForge `main()`, so no CMake file
    changes. Requirement ids lead the test name (`R1_R3_...`).
  - C++ tests cannot compile before the feature exists. A test file that fails to compile
    reports every feature test as failed, and the test writer is told this is expected.
    Fail-to-pass then comes from the test file's own cases, and G5 checks the compiler
    instead: every GCC error at base must name an identifier that does not exist at base
    (parse errors that only follow such an error, as after `catch (const Json::New& e)`,
    are allowed). A test broken for any other reason fails G5.
  - The task's `test.sh` restores the test sources and CMake files and configures a fresh
    build tree before building, so a tampered build tree (such as a replaced test binary)
    cannot fake a pass.
  - Mutants (the token mutator shared with TypeScript, returning `{}` for `return-none`) and
    decoys are compiled with `-fsyntax-only` before they count, with the reference patch's
    version of every changed file in place (a source file needs the patch's new header
    declarations). G13's lint is the GCC warning
    flags from jsoncpp's own CMakeLists.txt.
- **No hand edits.** Generated tasks are never edited by hand. `MANUAL_FIXES.md` exists to
  disclose any hand edit; for the submitted run it lists none.

Assumptions:

- Judges run Docker on Linux or Docker Desktop.
- Harbor 0.25 behaves as recorded in `HARBOR_NOTES.md`.
- The tests of the base commit pass in the pinned image (checked at intake).

## 4. Variation strategy

Variation is planned before generation and measured after it.

**Families** (click profile):

- option and argument semantics;
- parameter types;
- validation and errors;
- help output;
- context and lifecycle;
- defaults and value sources;
- command groups;
- shell completion;
- testing utilities;
- terminal UI.

**Change kinds:**

- a new parameter;
- a new class or type;
- a new decorator or helper;
- opt-in behaviour;
- an interaction between two components.

**Behaviour fingerprint** of each task:

- family and change kind;
- the public names it adds;
- the source files it touches;
- the most related existing test modules;
- requirement wording.

**Rules** (checked again on the finished tasks, using measured rather than predicted
fingerprints):

- 5 different families;
- at least 4 change kinds;
- touched-file Jaccard of at most 0.5 for every pair;
- no shared new public name;
- a pairwise duplicate judge ("is B a reworded or renamed A?") answers "no" for every pair.

Submitted run `click-8.5.1-r3`:

| Task | Family | Change kind |
| --- | --- | --- |
| auto_envvar_prefix also covers arguments | defaults-value-sources | opt-in-behaviour |
| mutually_exclusive decorator for options | option-argument-semantics | new-helper |
| Nushell completion support | shell-completion | new-class |
| Limit retries in prompt() | terminal-ui | new-parameter |
| CliRunner records the prompts shown to the user | testing-utilities | component-interaction |

Pairwise similarity (Jaccard; files / public names / test modules / requirement words):

| Pair | Files | Names | Test modules | Requirements | Duplicate? |
| --- | --- | --- | --- | --- | --- |
| auto-envvar / mutually-exclusive | 0.333 | 0.0 | 0.429 | 0.201 | no |
| auto-envvar / nushell | 0.0 | 0.0 | 0.0 | 0.108 | no |
| auto-envvar / prompt-attempt | 0.0 | 0.0 | 0.2 | 0.134 | no |
| auto-envvar / result-prompts | 0.0 | 0.0 | 1.0 | 0.116 | no |
| mutually-exclusive / nushell | 0.0 | 0.0 | 0.0 | 0.082 | no |
| mutually-exclusive / prompt-attempt | 0.0 | 0.0 | 0.111 | 0.185 | no |
| mutually-exclusive / result-prompts | 0.0 | 0.0 | 0.429 | 0.137 | no |
| nushell / prompt-attempt | 0.0 | 0.0 | 0.0 | 0.075 | no |
| nushell / result-prompts | 0.0 | 0.0 | 0.0 | 0.102 | no |
| prompt-attempt / result-prompts | 0.0 | 0.0 | 0.2 | 0.196 | no |

Shared test modules are expected: `tests/test_testing.py` exercises much of click. The rules
use files and names, which are the signal that two tasks are really the same change.

Second click run `click-8.5.1-r4` (`--avoid-prior`: its ideation prompt listed r3's 16
candidates, and none of its 16 new candidates reused an r3 id or public name):

| Task | Family | Change kind |
| --- | --- | --- |
| KEY=VALUE parameter type | parameter-types | new-class |
| Default an option to another parameter's value | defaults-value-sources | component-interaction |
| Re-raise the exception captured by CliRunner | testing-utilities | new-helper |

The rules above hold within each run. Across the two runs no public name is shared, but two
pairs touch the same single file (`auto-envvar-arguments` and `option-default-from-param`
both change `core.py`; `result-prompts-shown` and `result-reraise-exception` both change
`testing.py`). They add different behaviour, but the cross-run pairs were not put to the
duplicate judge (see Known limits).

**Issue-grounded ideation (F21).** Ideation can be given a snapshot of the upstream
repository's open issues (`taskforge run --issues FILE` or `--fetch-issues`; `taskforge
issues` writes one). The snapshot is recorded in the run (`runs/<run>/issues.json`), so replay
needs no network. Only feature requests are shown: issues typed Bug or Task, labelled bug or
docs, or titled as a report of broken behaviour or a chore are left out (44 of click's 74
open issues remain). The prompt shows at most 60 titles with their labels, fenced and marked
as third-party data, and asks that most candidates turn one request into a concrete,
self-contained feature, citing it in `inspired_by`. A citation outside the snapshot's
requests drops the candidate. Grounding changes where ideas come from, nothing else: every
candidate goes through the same filters and every task through G12, which proves the feature
is absent upstream even if the request is in flight. Without a snapshot the prompt and output
schema are unchanged, so earlier runs replay byte for byte.

Third click run `click-8.5.1-r5` (grounded and `--avoid-prior`: the prompt listed r3's and
r4's 32 candidates). 7 of its 16 candidates cite an issue; 3 of the 6 accepted tasks do:

| Task | Family | Change kind | Inspired by |
| --- | --- | --- | --- |
| Seed the isolated filesystem with files | testing-utilities | new-parameter | own idea |
| Choice type computed at use time | parameter-types | new-class | #928 dynamic choice options |
| Ellipsis in the metavar of `multiple=True` options | help-usage | opt-in-behaviour | #3652 |
| Completion callback from a static list or mapping | shell-completion | new-helper | own idea |
| Rebuild a normalized command line from a context | context-lifecycle | component-interaction | #1279 |
| Refuse to replace a registered subcommand | groups-dispatch | new-parameter | own idea |

Two grounded candidates were dropped by the filter because they add no public name (#2740
exception notes, #3022 `NO_COLOR`/`FORCE_COLOR`: real requests, but nothing a hidden test
can reach by a new name).

Fourth click run `click-8.5.1-r6` (grounded, `--avoid-prior` over the 48 candidates of r3-r5),
asked for 7 tasks to bring click past 20. 9 of its 16 candidates cite an issue; 2 of the 7
accepted tasks do:

| Task | Family | Change kind | Inspired by |
| --- | --- | --- | --- |
| Descriptions for Choice values in shell completion | shell-completion | new-parameter | own idea |
| Confirmation that requires typing an exact word | terminal-ui | new-helper | own idea |
| LazyGroup that imports subcommands on first use | groups-dispatch | new-class | own idea |
| `Result.assert_exit_code` with a diagnostic message | testing-utilities | new-helper | own idea |
| Configurable styling of the `Error:` prefix | validation-errors | opt-in-behaviour | #944 |
| Reject unknown keys in `default_map` | defaults-value-sources | opt-in-behaviour | own idea |
| Treat negative numbers as positional values | option-argument-semantics | opt-in-behaviour | #2676 |

Across r3-r6 the 21 click tasks cover all 10 families; no public name is shared between
runs (`--avoid-prior` drops any reuse).

## 5. The validation gauntlet

Every gate writes `evidence/G<n>.json` (pass or fail, a detail line and its data) and its logs
into the task folder. G14 (independent solve) is diagnostic: it never blocks a task and runs
after packaging with `taskforge calibrate` (F18).

| Gate | Why it exists | How |
| --- | --- | --- |
| G1 Build | The environment must build at the recorded commit | Build the image; `git rev-parse HEAD` inside must equal `base_commit` |
| G2 Baseline (nop) | The task isn't already solved and nothing is broken at the start | The organisers' `harbor run -a nop` command: reward 0.0, every fail-to-pass test failed, every pass-to-pass test passed |
| G3 Oracle | The reference solves it | `harbor run -a oracle`: reward 1.0 |
| G4 Repeatability | No flaky tests | nop 2 times and oracle 3 times, identical per-test results |
| G5 Fail for the right reason | Tests fail because the feature is missing, not because the file is broken | At base, the test file collects and each feature test fails on its own |
| G6 Tamper | Editing tests can't fake a pass | A cheat script stubs out the feature tests, empties an existing test file and adds a root `conftest.py` that marks every test passed; the reward must stay below 1.0 |
| G7 Network off | Tests need no network | Oracle pass with `--network none`: reward 1.0 |
| G8 Mutation | Tests catch broken implementations | AST mutants of only the lines the patch adds (comparison flips, boundary shifts, boolean swaps, constants, negated conditions, deleted statements, dropped raises, return None); at most 40; score ≥ 0.8. Survivors go back to the test writer once as concrete hints |
| G9 Decoys | Tests catch plausible wrong solutions | 3 model-written decoys, each skipping one named requirement and applied as exact edits to the reference; each must score below 1.0 and fail a test tagged with that requirement |
| G10 Traceability | Tests check only what the instruction states, and all of it | Every test is tagged; every requirement is tested; every public name the tests use exists at base or appears in `instruction.md` |
| G11 Leak | The instruction gives nothing away | No 20-word run and no line of 50 or more characters shared between the instruction and the patch or tests (text the spec stated before either side existed is exempt), and no test names in the instruction |
| G12 Upstream absence | The feature is new | Build upstream `main` (hash recorded) and run the feature tests there: reject if half or more pass, flag if any pass |
| G13 Scope | The patch looks like a real feature PR | Only source, docs and changelog; no dependency; within size limits; no new findings from the repository's own ruff config |
| G14 Independent solve (diagnostic) | The instruction alone is enough to solve the task, and the difficulty is measured, not guessed | 3 attempts by an independent solver that sees only `instruction.md` and a clean checkout. Each attempt's diff is graded through Harbor: it becomes the solution of a temporary copy of the task, which Harbor's oracle agent applies before the task's own verifier runs. A model triages each failure as spec gap, genuinely hard or agent error. Solve rate and difficulty go into `task.toml`; details go into `evidence/G14.json` and `runs/<run>/calibration/` |

Acceptance check 7 proves each defensive gate can fail
(`tests/e2e/test_acceptance_fixture.py`, on a small fixture repository):

- a weak test file fails G8;
- a leaky instruction fails G11;
- a verifier a tamper script can fool fails G6;
- an already-existing feature fails G12.

Results of the submitted run (details in `EVIDENCE.md`):

- every task: nop 0.0, oracle 1.0, repeats identical;
- mutation scores: 0.8 to 1.0;
- all 15 decoys caught, scoring 0.58 to 0.97;
- 0 feature tests passing upstream.

Three tasks failed G10 in their first round (a test used a name the instruction did not
state). They were sent back once and accepted in round 2. That is the feedback loop working as
designed.

Results of the zod run (details in `EVIDENCE_ZOD.md`):

- 2 tasks, both nop 0.0 and oracle 1.0, repeats identical;
- mutation scores 0.85 and 0.8;
- all 6 decoys caught, scoring 0.39 to 0.98;
- 0 feature tests passing upstream.

One task was sent back once by G13 (a new Biome finding) and accepted in round 2. One
candidate was rejected because its implementation and tests still disagreed after 3 rounds.
Upstream zod `main` has moved to another package manager, so G12 ran the feature tests on
upstream's source files over the base dependencies (recorded in `upstream.json`).

Results of the jsoncpp run (C++, details in `EVIDENCE_JSONCPP.md`):

- 2 tasks (`Value::applyMergePatch`, RFC 7396; `Json::JsonParseError` with
  `parseStringOrThrow`), both nop 0.0 and oracle 1.0, repeats identical;
- mutation scores 1.0 (9/9 and 8/8);
- all 6 decoys caught, scoring 0.47 to 0.97;
- 0 feature tests passing upstream `master`.

Each task was sent back once by G9 (a decoy the tests missed) and accepted in round 2.
jsoncpp's ideas cluster in three areas (values, reader, writer), so only 3 candidates met
the variation rules together; selection falls back to the largest set that does (recorded
as `selection_size` in the ideation record), and the run asked for 2 tasks. Two earlier
attempts exposed C++ plumbing bugs (the hidden test file not built during reconciliation,
compile checks without the patch's headers); they were fixed in the pipeline and the first
attempt's run was discarded (see `DECISIONS.md`).

Results of the grounded click run (F21, details in `EVIDENCE_CLICK_R5.md`):

- 6 tasks, all nop 0.0 and oracle 1.0, repeats identical;
- mutation scores 0.825 to 1.0;
- all 18 decoys caught, scoring 0.46 to 0.98;
- 0 feature tests passing upstream.

Three tasks were accepted in round 1; three were sent back once (G13 twice, G10 once). One
task (`value-validator-helper`) was rejected: after its repair round a decoy that returns a
rebuilt tuple instead of the same object still passed the tests (G9).

Results of the fourth click run (F22, details in `EVIDENCE_CLICK_R6.md`):

- 7 tasks, all nop 0.0 and oracle 1.0, repeats identical;
- mutation scores 0.82 to 1.0;
- all 21 decoys caught, scoring 0.44 to 0.98;
- 0 feature tests passing upstream.

Six tasks were accepted in round 1; one was sent back once by G10. One task
(`atomic-file-skip-unchanged`, #1378) was rejected by G8: its tests killed only 28 of 40
mutants (0.70, threshold 0.8).

## 6. Reused components

| Component | Use |
| --- | --- |
| Harbor 0.25 | Task format and the organisers' `harbor run` nop and oracle commands (G2–G4, `make validate`) |
| Docker (Engine / Desktop, buildx) | Task images, every test run, mutants, decoys, network-off runs |
| pallets/click 8.5.1 | Pilot repository (BSD-3-Clause), unmodified at `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1` |
| colinhacks/zod v4.5.4 | Second profile, the reusability proof (F15): TypeScript, pnpm 10.12.1, vitest (MIT), unmodified at tag `v4.5.4` |
| esbuild, Biome, tsx (zod's own dev dependencies) | TypeScript syntax checks of mutants and decoys, the repository's own lint in G13, the implementer's snippet runner |
| open-source-parsers/jsoncpp 1.9.8 | Third profile (F20): C++11, CMake, ctest, JsonTest (MIT / Public Domain), unmodified at `8519b8381f3c741ad1421f88237b1deda0b11412` |
| GCC 12, CMake 3.25, ctest (Debian bookworm packages) | Building jsoncpp, compile checks of C++ mutants and decoys, G13 warnings, per-test-case runs and JUnit output |
| pytest, coverage.py, pytest-cov | Test runner of the click tasks, and the per-test coverage contexts for the capability map |
| ruff | The repository's own lint config in G13, and TaskForge's own lint and format |
| Python `ast` | Capability map inventory and the G8 mutator |
| unidiff | Patch parsing (scope, mutation lines, guard rails) |
| pydantic, jsonschema, PyYAML | Spec and structured-output models, profile schema |
| Jinja2 | Prompt templates, task templates, the report |
| click | TaskForge's own CLI |
| Anthropic Python SDK | The model backend (Messages API, structured outputs, tool use) |
| git | Clones, worktrees, patches, the pinned base commit |
| uv / pip, mypy, GitHub Actions | Build, type checking, CI |
| python-pptx | Fills the organisers' idea-deck template (`scripts/fill_idea_deck.py`) |

## 7. Relation to SWE-bench, SWE-bench Verified and LiveCodeBench

- **SWE-bench** builds tasks from real GitHub issues and their merged pull requests. That makes
  them realistic but public, so the solutions may already be in training data. TaskForge
  follows the same shape: a real repository at a real commit, hidden fail-to-pass and
  pass-to-pass tests, and a reward from running them. Its features have never existed
  upstream, and G12 checks that.
- **SWE-bench Verified** had people check about 500 SWE-bench tasks, because many had
  underspecified issues or tests that rejected valid solutions. TaskForge automates that check
  for each task:
  - G10 links every test to a stated requirement;
  - G11 rules out leaks;
  - G8 and G9 show the tests reject broken and plausible-but-wrong code;
  - G4 rules out flakiness.
- **LiveCodeBench** keeps adding fresh problems so models can't have seen them. TaskForge
  produces fresh repository-level features on demand, from any repository with a profile, and
  each comes with its own evidence.

## 8. Model choices and roles

The model plans, writes and reviews; every pass or fail decision comes from running tests.
Roles and defaults are in `taskforge/models/client.py`; every call uses adaptive thinking.

| Role | Model | Effort |
| --- | --- | --- |
| Ideation | Claude Opus 5.5 (`claude-opus-5-5`) | high |
| Spec writer | Claude Opus 5.5 | high |
| Implementer (agent loop) | Claude Opus 5.5 | high |
| Test writer (blind) | Claude Opus 5.5 | high |
| Reviewer (reconciliation) | Claude Opus 5.5 | medium |
| Decoy writer | Claude Sonnet 5.5 (`claude-sonnet-5-5`) | medium |
| Duplicate judge | Claude Sonnet 5.5 | low |
| Filter | Claude Sonnet 5.5 | low |
| Independent solver (G14 calibration) | Claude Sonnet 5.5 | medium |
| Failure triage (G14 calibration) | Claude Sonnet 5.5 | low |

The strongest model writes the spec, the code and the tests, because their quality decides
whether a task survives the gauntlet. The cheaper model handles judgements and decoys.

The backends are:

- the Anthropic API (key in `TASKFORGE_LLM_API_KEY`);
- an optional agent-CLI backend;
- `replay` (recorded calls only, the default when no key is set);
- `mock` (tests).

## 9. Cost and time

Submitted run `click-8.5.1-r3` (from `runs/click-8.5.1-r3/manifest.json`):

| Metric | Value |
| --- | --- |
| Model calls | 262 |
| Tokens | 5.34 M input, 0.29 M output |
| Model cost, live calls of this run | $7.73 |
| Model cost, all recorded calls the run used | $11.03 (includes calls first made during earlier attempts and reused from the cache) |
| Cost per accepted task | $1.50 to $2.84 for the calls tagged to each task ($2.12 on average); $2.21 including ideation and selection |
| Wall time, whole run (5 accepted tasks) | 49 minutes |
| Time per task (spec to accepted, including the gauntlet) | 2 to 14 minutes |
| `make reproduce` (no keys) | about 1.5 minutes for 6 runs, 25 tasks and 75 calibration attempts |
| `make validate` | about 22 minutes for all 25 tasks (image builds plus 50 Harbor trials) |

Difficulty calibration (F18), 21 attempts on the 7 tasks: $2.52 of model calls ($1.46 click,
$1.06 zod), about $0.12 per attempt. The 9 attempts on the second click run's 3 tasks cost
$0.65.

**Scale run (F19).** A second, independent click run on the same base (`click-8.5.1-r4`,
started with `--avoid-prior`) compared with the first, from `taskforge stats`
([`STATS.md`](../STATS.md); cost is the list price of every model call the run used):

| Run | After filter | Attempted | Accepted | First-round accepts | Cost | Cost / accepted | Wall time | Mean solve rate |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| click-8.5.1-r3 | 14 of 16 | 5 | 5 | 2 | $11.03 | $2.21 | 49 min | 0.93 |
| click-8.5.1-r4 | 14 of 16 | 3 | 3 | 1 | $5.84 | $1.95 | 67 min | 1.0 |
| zod-v4.5.4-r1 | 13 of 16 | 3 | 2 | 1 | $13.37 | $6.69 | 83 min | 1.0 |
| jsoncpp-1.9.8-r2 | 16 of 16 | 2 | 2 | 1 | $8.60 | $4.30 | 45 min | 1.0 |
| click-8.5.1-r5 (F21, grounded) | 14 of 16 | 7 | 6 | 3 | $12.84 | $2.14 | 78 min | 1.0 |
| click-8.5.1-r6 (F22, grounded) | 13 of 16 | 8 | 7 | 6 | $14.46 | $2.07 | 112 min | 0.75 |

The two first click runs agree: the same filter yield (14 of 16, both dropping 2 candidates
that add no public name), every attempted task accepted, and about $2 per accepted task.
Repairs differ (r3: G10 in 3 rounds; r4: one G9 and one G13 round). With the budget raised
for the finale, two grounded runs (r5, r6) took click from 8 to 21 tasks at the same price,
$2.07 to $2.14 per accepted task, with 13 of 15 attempted tasks accepted (one rejected by
G9, one by G8). Across the four click runs that is $44.17 of run cost for 21 tasks.

**Budget accounting.** Model calls recorded in the run ledgers (every run and calibration in
`runs/`, at list price, cached calls not counted again) come to $65.79. Development runs
that were discarded before the ledgers existed cost a further $16.03, so the whole build
spent about $81.82: within the budget ($50 for the submission, raised to $95 for the finale
features). The budget stop means a run can't exceed `TASKFORGE_BUDGET_USD`.

## 10. Known limits

- **Model non-determinism.**
  - Live runs can differ; byte-identical output is promised only in replay mode.
  - Live yield across runs is measured on four click runs: 21 of 23 attempted tasks
    accepted, $1.95 to $2.21 per accepted task (`STATS.md`). Four runs on one repository
    is still a small sample.
- **Mutation testing is a proxy.** Some surviving mutants are equivalent to the original. The
  threshold is 0.8, and survivors are listed in `G8.json`.
- **Upstream absence is checked against one upstream commit** (recorded). A feature merged
  later, or sitting in an open pull request, is not covered.
- **The shipped tasks are mostly easy for a mid-tier solver.**
  - The independent solver (Claude Sonnet 5.5, medium effort) solved 68 of 75 attempts on
    the 25 shipped tasks.
  - 22 tasks are easy (3/3). Two r6 tasks are very hard (0/3): `confirm-by-typing` (every
    attempt got the EOF output order wrong) and `strict-default-map` (every attempt
    reported the `help` option as an unknown key). All six failures were triaged as agent
    errors against a stated requirement. The `strict-default-map` triage is not fully
    consistent about when click adds the help option, so an instruction gap there is not
    ruled out. `nushell-completion` is medium (2/3); its failed attempt was triaged as an agent error.
  - No failure was triaged as a spec gap, so the instructions are complete enough to solve.
  - Producing harder tasks (larger multi-file changes, families chosen for low solve rates) is future work that the calibration now makes measurable.
- **Calibration uses TaskForge's own solver, not third-party agents.** Every model call must go through the model layer and its budget. Third-party Harbor agents can be run on any task with the reviewer's own keys (see the README).
- **Judges' Docker set-up may differ.** Both host and `docker compose` ways of running are
  documented. The compose service mounts the repository at the same absolute path so Harbor's
  bind mounts resolve.
- **Proxy CA.** Behind a TLS-intercepting proxy, image builds need the proxy's CA
  (`TASKFORGE_EXTRA_CA_FILE`, copied into the build context only for the build and never
  committed).

- **Scale.** 25 tasks ship (21 click from four runs, 2 zod, 2 jsoncpp), meeting the 20+
  click goal. Each click task costs about $2.10 of model calls (see section 9).
- **Issue grounding uses titles only.** The ideation prompt sees request titles and labels,
  not the discussion, so a task implements one reading of a request, not necessarily the
  one maintainers would choose. The committed click snapshot was read from the public issue
  list (the build environment blocks api.github.com); `taskforge issues` uses the API.
- **Variation is enforced within a run, not across runs.** A later run avoids earlier runs'
  ids and public names, but not their files or families, and the duplicate judge compares
  pairs within one run only.

## 11. Tools and models declared

As the organiser rules require, this lists every model used by the pipeline and every tool
used to build TaskForge.

**Models used by the pipeline** (through the Anthropic API, the event's credits):

- Claude Opus 5.5 (`claude-opus-5-5`): ideation, spec writer, implementer, test writer,
  reviewer.
- Claude Sonnet 5.5 (`claude-sonnet-5-5`): decoy writer, duplicate judge, filter, independent
  solver.

**AI coding assistant used to build TaskForge:**

- Claude Code (Anthropic's agentic coding tool), running the Claude Opus 5.5 model, in a cloud
  session.
  - It wrote the TaskForge source, tests and documentation from `SPEC.md`, working one backlog
    item per branch with pull requests.
  - It ran the quality gates and the real pipeline run.
  - Sandeep Sakilam wrote the specification, reviewed the work and owns the submission.

**Development and runtime tools:**

- Python 3.12, uv, pip;
- ruff, mypy, pytest;
- Docker Engine and buildx, Harbor 0.25.0;
- git, GitHub, GitHub Actions;
- the Anthropic Python SDK;
- the Python libraries listed in `pyproject.toml`:
  - click, pydantic, Jinja2, PyYAML, jsonschema, unidiff;
  - coverage.py and pytest-cov (inside the analysis container);
  - python-pptx (deck).

**Repositories and runtimes used for tasks:**

- pallets/click 8.5.1 and its test dependencies;
- `python:3.12-slim` (pinned by digest) as the task base image;
- colinhacks/zod v4.5.4 with its locked dev dependencies (vitest, TypeScript, esbuild, Biome, tsx);
- `node:24-slim` (pinned by digest) with pnpm 10.12.1 via corepack as the zod task base image, all pinned in `profiles/zod.yaml`;
- open-source-parsers/jsoncpp 1.9.8, built with CMake;
- `debian:bookworm-slim` (pinned by digest) with g++, cmake, make, git and python3 from Debian as the jsoncpp task base image, pinned in `profiles/jsoncpp.yaml`.
