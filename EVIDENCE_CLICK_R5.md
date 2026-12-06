# Evidence

Run `click-8.5.1-r5` on https://github.com/pallets/click at `8.5.1` (`cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`).
Upstream head checked for absence: `main` @ `08b803cf32ceb2ae6a772c62d5da42757a897d44`.
Full report: [`runs/click-8.5.1-r5/report/index.html`](runs/click-8.5.1-r5/report/index.html). Model cost of the run: $12.84.

## Tasks

| Task | Family | Change kind | nop | oracle | Repeats (nop / oracle) | Mutation | Decoys (score) | Upstream | Evidence |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Seed the isolated filesystem with files | testing-utilities | new-parameter | 0.0 | 1.0 | 0.0, 0.0 / 1.0, 1.0, 1.0 | 0.825 (33/40) | R3 0.8913, R4 0.9783, R8 0.9565 | 0 pass | [isolated-filesystem-initial-files](tasks/click-8.5.1/isolated-filesystem-initial-files/evidence) |
| Choice type whose choices are computed at use time | parameter-types | new-class | 0.0 | 1.0 | 0.0, 0.0 / 1.0, 1.0, 1.0 | 1.0 (9/9) | R1 0.6364, R6 0.8485, R7 0.9697 | 0 pass | [lazy-choice-type](tasks/click-8.5.1/lazy-choice-type/evidence) |
| Append an ellipsis to the metavar of options that accept multiple uses | help-usage | opt-in-behaviour | 0.0 | 1.0 | 0.0, 0.0 / 1.0, 1.0, 1.0 | 1.0 (13/13) | R2 0.8966, R3 0.8621, R7 0.9655 | 0 pass | [multiple-option-ellipsis](tasks/click-8.5.1/multiple-option-ellipsis/evidence) |
| Helper to build a completion callback from a static list or mapping | shell-completion | new-helper | 0.0 | 1.0 | 0.0, 0.0 / 1.0, 1.0, 1.0 | 1.0 (24/24) | R1 0.8276, R3 0.9655, R6 0.9655 | 0 pass | [static-completer-helper](tasks/click-8.5.1/static-completer-helper/evidence) |
| Rebuild a normalized command line from a context's parameters | context-lifecycle | component-interaction | 0.0 | 1.0 | 0.0, 0.0 / 1.0, 1.0, 1.0 | 0.95 (38/40) | R1 0.975, R4 0.925, R6 0.95 | 0 pass | [context-reconstruct-args](tasks/click-8.5.1/context-reconstruct-args/evidence) |
| Refuse to silently replace an already registered subcommand | groups-dispatch | new-parameter | 0.0 | 1.0 | 0.0, 0.0 / 1.0, 1.0, 1.0 | 1.0 (5/5) | R2 0.4643, R5 0.8214, R6 0.9286 | 0 pass | [add-command-no-replace](tasks/click-8.5.1/add-command-no-replace/evidence) |

Every accepted task passed all required gates G1-G13:
G1 Build, G2 Baseline (nop), G3 Oracle, G4 Repeatability, G5 Fail for the right reason, G6 Tamper, G7 Network off, G8 Mutation, G9 Decoys, G10 Traceability, G11 Leak, G12 Upstream absence, G13 Scope.

## Difficulty calibration (G14, diagnostic)

Each task was attempted 3 times by an independent solver that saw only `instruction.md`; each attempt was graded through Harbor with the task's own verifier. Model cost of the calibration: $1.44.

| Task | Solver | Solved | Rewards | Difficulty |
| --- | --- | --- | --- | --- |
| add-command-no-replace | claude-sonnet-5-5 (medium) | 3/3 | 1.0, 1.0, 1.0 | easy |
| context-reconstruct-args | claude-sonnet-5-5 (medium) | 3/3 | 1.0, 1.0, 1.0 | easy |
| isolated-filesystem-initial-files | claude-sonnet-5-5 (medium) | 3/3 | 1.0, 1.0, 1.0 | easy |
| lazy-choice-type | claude-sonnet-5-5 (medium) | 3/3 | 1.0, 1.0, 1.0 | easy |
| multiple-option-ellipsis | claude-sonnet-5-5 (medium) | 3/3 | 1.0, 1.0, 1.0 | easy |
| static-completer-helper | claude-sonnet-5-5 (medium) | 3/3 | 1.0, 1.0, 1.0 | easy |
| value-validator-helper | claude-sonnet-5-5 (medium) | 3/3 | 1.0, 1.0, 1.0 | easy |

Failed attempts, triaged:
- None.

## Funnel

| Stage | Count |
| --- | --- |
| Candidates generated | 16 |
| After filters | 14 |
| Built | 7 |
| Reached the gauntlet | 7 |
| Accepted | 6 |

Dropped candidates:
- `exception-notes-in-errors` (filter): adds no new public name (nothing to observe)
- `no-color-force-color-env` (filter): adds no new public name (nothing to observe)
- `value-validator-helper` (gauntlet): G9: R1: score 0.94, tagged failures 1; R2: score 0.98, tagged failures 0; R6: score 0.94, tagged failures 3
Decoys the tests did not catch (strengthen tests for these requirements):
- R2: The callback returns a rebuilt tuple for multiple or nargs values instead of the identical object it was given, so the value is no longer the same object (the scalar case still works).

## Issue grounding

Ideation was given 44 open feature requests (of 74 open issues) from a snapshot of the upstream issue tracker (https://github.com/pallets/click/issues?q=is:issue+is:open (all 74 open issues, pages 1-3; titles, labels and issue types read from the public issue list because the build environment's network policy blocks api.github.com), 2026-12-06T00:00:00Z). Upstream absence was still checked for every task (G12).

| Task | Inspired by |
| --- | --- |
| isolated-filesystem-initial-files | none (own idea) |
| lazy-choice-type | [#928](https://github.com/pallets/click/issues/928) dynamic choice options |
| multiple-option-ellipsis | [#3652](https://github.com/pallets/click/issues/3652) Automatically append ellipsis (`...`) to metavars when `multiple=True` in options |
| static-completer-helper | none (own idea) |
| context-reconstruct-args | [#1279](https://github.com/pallets/click/issues/1279) provide access to a normalized list of args that will result in the same params |
| add-command-no-replace | none (own idea) |

## Failure cases and what was done

- `isolated-filesystem-initial-files`: round 1 failed G13; round 2 failed nothing. Sent back once, then accepted.
- `static-completer-helper`: round 1 failed G13; round 2 failed nothing. Sent back once, then accepted.
- `context-reconstruct-args`: round 1 failed G10; round 2 failed nothing. Sent back once, then accepted.
- `value-validator-helper`: round 1 failed G9; round 2 failed G9. Rejected: G9: R1: score 0.94, tagged failures 1; R2: score 0.98, tagged failures 0; R6: score 0.94, tagged failures 3
Decoys the tests did not catch (strengthen tests for these requirements):
- R2: The callback returns a rebuilt tuple for multiple or nargs values instead of the identical object it was given, so the value is no longer the same object (the scalar case still works).

## Variation

- distinct_families: yes
- change_kinds_at_least_4: yes
- file_jaccard_at_most_0.5: NO
- no_shared_public_names: yes
- duplicate_judge_all_no: yes

| Pair | Files | Public names | Test modules | Requirements | Duplicate judge |
| --- | --- | --- | --- | --- | --- |
| isolated-filesystem-initial-files / lazy-choice-type | 0.0 | 0.0 | 0.5 | 0.123 | no |
| isolated-filesystem-initial-files / multiple-option-ellipsis | 0.0 | 0.0 | 1.0 | 0.095 | no |
| isolated-filesystem-initial-files / static-completer-helper | 0.0 | 0.0 | 0.0 | 0.126 | no |
| isolated-filesystem-initial-files / context-reconstruct-args | 0.0 | 0.0 | 1.0 | 0.112 | - |
| isolated-filesystem-initial-files / add-command-no-replace | 0.0 | 0.0 | 1.0 | 0.113 | - |
| lazy-choice-type / multiple-option-ellipsis | 0.0 | 0.0 | 0.5 | 0.193 | no |
| lazy-choice-type / static-completer-helper | 0.0 | 0.0 | 0.0 | 0.183 | no |
| lazy-choice-type / context-reconstruct-args | 0.0 | 0.0 | 0.5 | 0.163 | - |
| lazy-choice-type / add-command-no-replace | 0.0 | 0.0 | 0.5 | 0.136 | - |
| multiple-option-ellipsis / static-completer-helper | 0.0 | 0.0 | 0.0 | 0.083 | no |
| multiple-option-ellipsis / context-reconstruct-args | 1.0 | 0.0 | 1.0 | 0.148 | - |
| multiple-option-ellipsis / add-command-no-replace | 1.0 | 0.0 | 1.0 | 0.17 | - |
| static-completer-helper / context-reconstruct-args | 0.0 | 0.0 | 0.0 | 0.133 | - |
| static-completer-helper / add-command-no-replace | 0.0 | 0.0 | 0.0 | 0.1 | - |
| context-reconstruct-args / add-command-no-replace | 1.0 | 0.0 | 1.0 | 0.1 | - |
