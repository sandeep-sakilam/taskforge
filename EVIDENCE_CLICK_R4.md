# Evidence

Run `click-8.5.1-r4` on https://github.com/pallets/click at `8.5.1` (`cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`).
Upstream head checked for absence: `main` @ `08b803cf32ceb2ae6a772c62d5da42757a897d44`.
Full report: [`runs/click-8.5.1-r4/report/index.html`](runs/click-8.5.1-r4/report/index.html). Model cost of the run: $5.84.

## Tasks

| Task | Family | Change kind | nop | oracle | Repeats (nop / oracle) | Mutation | Decoys (score) | Upstream | Evidence |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| KEY=VALUE parameter type | parameter-types | new-class | 0.0 | 1.0 | 0.0, 0.0 / 1.0, 1.0, 1.0 | 1.0 (27/27) | R2 0.5161, R3 0.9032, R6 0.9677 | 0 pass | [key-value-pair-type](tasks/click-8.5.1/key-value-pair-type/evidence) |
| Default an option to another parameter's value | defaults-value-sources | component-interaction | 0.0 | 1.0 | 0.0, 0.0 / 1.0, 1.0, 1.0 | 1.0 (40/40) | R1 0.7949, R2 0.8974, R5 0.9231 | 0 pass | [option-default-from-param](tasks/click-8.5.1/option-default-from-param/evidence) |
| Re-raise the exception captured by CliRunner | testing-utilities | new-helper | 0.0 | 1.0 | 0.0, 0.0 / 1.0, 1.0, 1.0 | 1.0 (12/12) | R2 0.8333, R3 0.8333, R7 0.875 | 0 pass | [result-reraise-exception](tasks/click-8.5.1/result-reraise-exception/evidence) |

Every accepted task passed all required gates G1-G13:
G1 Build, G2 Baseline (nop), G3 Oracle, G4 Repeatability, G5 Fail for the right reason, G6 Tamper, G7 Network off, G8 Mutation, G9 Decoys, G10 Traceability, G11 Leak, G12 Upstream absence, G13 Scope.

## Difficulty calibration (G14, diagnostic)

Each task was attempted 3 times by an independent solver that saw only `instruction.md`; each attempt was graded through Harbor with the task's own verifier. Model cost of the calibration: $0.65.

| Task | Solver | Solved | Rewards | Difficulty |
| --- | --- | --- | --- | --- |
| key-value-pair-type | claude-sonnet-5-5 (medium) | 3/3 | 1.0, 1.0, 1.0 | easy |
| option-default-from-param | claude-sonnet-5-5 (medium) | 3/3 | 1.0, 1.0, 1.0 | easy |
| result-reraise-exception | claude-sonnet-5-5 (medium) | 3/3 | 1.0, 1.0, 1.0 | easy |

Failed attempts, triaged:
- None.

## Funnel

| Stage | Count |
| --- | --- |
| Candidates generated | 16 |
| After filters | 14 |
| Built | 3 |
| Reached the gauntlet | 3 |
| Accepted | 3 |

Dropped candidates:
- `intrange-completion` (filter): adds no new public name (nothing to observe)
- `tuple-positional-completion` (filter): adds no new public name (nothing to observe)

## Failure cases and what was done

- `key-value-pair-type`: round 1 failed G13; round 2 failed nothing. Sent back once, then accepted.
- `option-default-from-param`: round 1 failed G9; round 2 failed nothing. Sent back once, then accepted.

## Variation

- distinct_families: yes
- change_kinds_at_least_4: yes
- file_jaccard_at_most_0.5: yes
- no_shared_public_names: yes
- duplicate_judge_all_no: yes

| Pair | Files | Public names | Test modules | Requirements | Duplicate judge |
| --- | --- | --- | --- | --- | --- |
| key-value-pair-type / option-default-from-param | 0.0 | 0.0 | 0.5 | 0.218 | no |
| key-value-pair-type / result-reraise-exception | 0.0 | 0.0 | 0.5 | 0.15 | no |
| option-default-from-param / result-reraise-exception | 0.0 | 0.0 | 1.0 | 0.14 | no |
