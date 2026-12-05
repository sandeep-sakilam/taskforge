# Evidence

Run `click-8.5.1-r3` on https://github.com/pallets/click at `8.5.1` (`cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`).
Upstream head checked for absence: `main` @ `08b803cf32ceb2ae6a772c62d5da42757a897d44`.
Full report: [`runs/click-8.5.1-r3/report/index.html`](runs/click-8.5.1-r3/report/index.html). Model cost of the run: $11.03.

## Tasks

| Task | Family | Change kind | nop | oracle | Repeats (nop / oracle) | Mutation | Decoys (score) | Upstream | Evidence |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| auto_envvar_prefix also covers arguments | defaults-value-sources | opt-in-behaviour | 0.0 | 1.0 | 0.0, 0.0 / 1.0, 1.0, 1.0 | 0.9474 (18/19) | R1 0.5758, R3 0.9091, R5 0.8788 | 0 pass | [auto-envvar-arguments](tasks/click-8.5.1/auto-envvar-arguments/evidence) |
| mutually_exclusive decorator for options | option-argument-semantics | new-helper | 0.0 | 1.0 | 0.0, 0.0 / 1.0, 1.0, 1.0 | 0.9 (36/40) | R4 0.92, R5 0.9, R6 0.96 | 0 pass | [mutually-exclusive-decorator](tasks/click-8.5.1/mutually-exclusive-decorator/evidence) |
| Nushell completion support | shell-completion | new-class | 0.0 | 1.0 | 0.0, 0.0 / 1.0, 1.0, 1.0 | 0.96 (24/25) | R3 0.9655, R5 0.8966, R6 0.8966 | 0 pass | [nushell-completion](tasks/click-8.5.1/nushell-completion/evidence) |
| Limit retries in prompt() | terminal-ui | new-parameter | 0.0 | 1.0 | 0.0, 0.0 / 1.0, 1.0, 1.0 | 1.0 (18/18) | R1 0.6061, R4 0.9394, R7 0.9394 | 0 pass | [prompt-attempt-limit](tasks/click-8.5.1/prompt-attempt-limit/evidence) |
| CliRunner records the prompts shown to the user | testing-utilities | component-interaction | 0.0 | 1.0 | 0.0, 0.0 / 1.0, 1.0, 1.0 | 0.8 (12/15) | R3 0.8788, R4 0.9091, R7 0.9697 | 0 pass | [result-prompts-shown](tasks/click-8.5.1/result-prompts-shown/evidence) |

Every accepted task passed all required gates G1-G13:
G1 Build, G2 Baseline (nop), G3 Oracle, G4 Repeatability, G5 Fail for the right reason, G6 Tamper, G7 Network off, G8 Mutation, G9 Decoys, G10 Traceability, G11 Leak, G12 Upstream absence, G13 Scope.

## Difficulty calibration (G14, diagnostic)

Each task was attempted 3 times by an independent solver that saw only `instruction.md`; each attempt was graded through Harbor with the task's own verifier. Model cost of the calibration: $1.46.

| Task | Solver | Solved | Rewards | Difficulty |
| --- | --- | --- | --- | --- |
| auto-envvar-arguments | claude-sonnet-5-5 (medium) | 3/3 | 1.0, 1.0, 1.0 | easy |
| mutually-exclusive-decorator | claude-sonnet-5-5 (medium) | 3/3 | 1.0, 1.0, 1.0 | easy |
| nushell-completion | claude-sonnet-5-5 (medium) | 2/3 | 1.0, 1.0, 0.0 | medium |
| prompt-attempt-limit | claude-sonnet-5-5 (medium) | 3/3 | 1.0, 1.0, 1.0 | easy |
| result-prompts-shown | claude-sonnet-5-5 (medium) | 3/3 | 1.0, 1.0, 1.0 | easy |

Failed attempts, triaged:
- `nushell-completion` attempt 3: agent_error. The agent only edited docs/shell-completion.md and never added NushellComplete to click/shell_completion.py, so every test fails with ImportError or exit code 1. The description clearly asks for the class, its registration under 'nu', and the source template.

## Funnel

| Stage | Count |
| --- | --- |
| Candidates generated | 16 |
| After filters | 14 |
| Built | 5 |
| Reached the gauntlet | 5 |
| Accepted | 5 |

Dropped candidates:
- `choice-did-you-mean` (filter): adds no new public name (nothing to observe)
- `bool-value-completion` (filter): adds no new public name (nothing to observe)

## Failure cases and what was done

- `auto-envvar-arguments`: round 1 failed G10; round 2 failed nothing. Sent back once, then accepted.
- `prompt-attempt-limit`: round 1 failed G10; round 2 failed nothing. Sent back once, then accepted.
- `result-prompts-shown`: round 1 failed G10; round 2 failed nothing. Sent back once, then accepted.

## Variation

- distinct_families: yes
- change_kinds_at_least_4: yes
- file_jaccard_at_most_0.5: yes
- no_shared_public_names: yes
- duplicate_judge_all_no: yes

| Pair | Files | Public names | Test modules | Requirements | Duplicate judge |
| --- | --- | --- | --- | --- | --- |
| auto-envvar-arguments / mutually-exclusive-decorator | 0.333 | 0.0 | 0.429 | 0.201 | no |
| auto-envvar-arguments / nushell-completion | 0.0 | 0.0 | 0.0 | 0.108 | no |
| auto-envvar-arguments / prompt-attempt-limit | 0.0 | 0.0 | 0.2 | 0.134 | no |
| auto-envvar-arguments / result-prompts-shown | 0.0 | 0.0 | 1.0 | 0.116 | no |
| mutually-exclusive-decorator / nushell-completion | 0.0 | 0.0 | 0.0 | 0.082 | no |
| mutually-exclusive-decorator / prompt-attempt-limit | 0.0 | 0.0 | 0.111 | 0.185 | no |
| mutually-exclusive-decorator / result-prompts-shown | 0.0 | 0.0 | 0.429 | 0.137 | no |
| nushell-completion / prompt-attempt-limit | 0.0 | 0.0 | 0.0 | 0.075 | no |
| nushell-completion / result-prompts-shown | 0.0 | 0.0 | 0.0 | 0.102 | no |
| prompt-attempt-limit / result-prompts-shown | 0.0 | 0.0 | 0.2 | 0.196 | no |
