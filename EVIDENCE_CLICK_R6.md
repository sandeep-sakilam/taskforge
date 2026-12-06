# Evidence

Run `click-8.5.1-r6` on https://github.com/pallets/click at `8.5.1` (`cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`).
Upstream head checked for absence: `main` @ `08b803cf32ceb2ae6a772c62d5da42757a897d44`.
Full report: [`runs/click-8.5.1-r6/report/index.html`](runs/click-8.5.1-r6/report/index.html). Model cost of the run: $14.46.

## Tasks

| Task | Family | Change kind | nop | oracle | Repeats (nop / oracle) | Mutation | Decoys (score) | Upstream | Evidence |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Descriptions for Choice values in shell completion | shell-completion | new-parameter | 0.0 | 1.0 | 0.0, 0.0 / 1.0, 1.0, 1.0 | 1.0 (21/21) | R2 0.9355, R4 0.871, R5 0.9032 | 0 pass | [choice-completion-help](tasks/click-8.5.1/choice-completion-help/evidence) |
| Confirmation that requires typing an exact word | terminal-ui | new-helper | 0.0 | 1.0 | 0.0, 0.0 / 1.0, 1.0, 1.0 | 1.0 (26/26) | R2 0.9091, R3 0.9773, R6 0.9545 | 0 pass | [confirm-by-typing](tasks/click-8.5.1/confirm-by-typing/evidence) |
| LazyGroup that imports subcommands on first use | groups-dispatch | new-class | 0.0 | 1.0 | 0.0, 0.0 / 1.0, 1.0, 1.0 | 1.0 (40/40) | R2 0.9608, R3 0.9804, R7 0.9608 | 0 pass | [lazy-group-class](tasks/click-8.5.1/lazy-group-class/evidence) |
| Result.assert_exit_code with a diagnostic failure message | testing-utilities | new-helper | 0.0 | 1.0 | 0.0, 0.0 / 1.0, 1.0, 1.0 | 1.0 (12/12) | R1 0.6522, R4 0.8261, R6 0.8696 | 0 pass | [result-assert-exit-code](tasks/click-8.5.1/result-assert-exit-code/evidence) |
| Configurable styling of the 'Error:' prefix | validation-errors | opt-in-behaviour | 0.0 | 1.0 | 0.0, 0.0 / 1.0, 1.0, 1.0 | 0.9 (36/40) | R2 0.4355, R3 0.7903, R5 0.9677 | 0 pass | [styled-error-prefix](tasks/click-8.5.1/styled-error-prefix/evidence) |
| Reject unknown keys in default_map | defaults-value-sources | opt-in-behaviour | 0.0 | 1.0 | 0.0, 0.0 / 1.0, 1.0, 1.0 | 0.925 (37/40) | R4 0.9744, R5 0.8462, R6 0.9231 | 0 pass | [strict-default-map](tasks/click-8.5.1/strict-default-map/evidence) |
| Treat negative numbers as positional values | option-argument-semantics | opt-in-behaviour | 0.0 | 1.0 | 0.0, 0.0 / 1.0, 1.0, 1.0 | 0.8214 (23/28) | R1 0.8654, R3 0.9615, R6 0.9615 | 0 pass | [negative-number-positionals](tasks/click-8.5.1/negative-number-positionals/evidence) |

Every accepted task passed all required gates G1-G13:
G1 Build, G2 Baseline (nop), G3 Oracle, G4 Repeatability, G5 Fail for the right reason, G6 Tamper, G7 Network off, G8 Mutation, G9 Decoys, G10 Traceability, G11 Leak, G12 Upstream absence, G13 Scope.

## Difficulty calibration (G14, diagnostic)

Each task was attempted 3 times by an independent solver that saw only `instruction.md`; each attempt was graded through Harbor with the task's own verifier. Model cost of the calibration: $1.78.

| Task | Solver | Solved | Rewards | Difficulty |
| --- | --- | --- | --- | --- |
| atomic-file-skip-unchanged | claude-sonnet-5-5 (medium) | 3/3 | 1.0, 1.0, 1.0 | easy |
| choice-completion-help | claude-sonnet-5-5 (medium) | 3/3 | 1.0, 1.0, 1.0 | easy |
| confirm-by-typing | claude-sonnet-5-5 (medium) | 0/3 | 0.9545454545454546, 0.9545454545454546, 0.9545454545454546 | very hard |
| lazy-group-class | claude-sonnet-5-5 (medium) | 3/3 | 1.0, 1.0, 1.0 | easy |
| negative-number-positionals | claude-sonnet-5-5 (medium) | 3/3 | 1.0, 1.0, 1.0 | easy |
| result-assert-exit-code | claude-sonnet-5-5 (medium) | 3/3 | 1.0, 1.0, 1.0 | easy |
| strict-default-map | claude-sonnet-5-5 (medium) | 0/3 | 0.9743589743589743, 0.9743589743589743, 0.9743589743589743 | very hard |
| styled-error-prefix | claude-sonnet-5-5 (medium) | 3/3 | 1.0, 1.0, 1.0 | easy |

Failed attempts, triaged:
- `confirm-by-typing` attempt 1: agent_error. On EOF the output was "Aborted!\nDelete the database? Type 'mydb' to confirm: ", so the prompt came after the Aborted! text. The agent used `_readline_prompt(visible_prompt_func, prompt, err)`, which skips the `click.confirm` pattern of echoing a newline before raising Abort. The description says to read input the same way `click.confirm` does and gives the expected EOF output ("...confirm: Aborted!\n"), so the agent did not follow it.
- `confirm-by-typing` attempt 2: agent_error. The spec's EOF example expects "Delete the database? Type 'mydb' to confirm: Aborted!\n". On EOF, click.confirm/prompt echo a newline before raising Abort, which puts "Aborted!" on the prompt line. The agent's `except` block raised Abort without echoing that newline, so the output came out as "Aborted!\nDelete the database? ..." with the streams interleaved. The description said the helper should read input the same way `click.confirm` does, so the agent should have copied its EOF handling.
- `confirm-by-typing` attempt 3: agent_error. R5 gives the exact EOF output "Delete the database? Type 'mydb' to confirm: Aborted!\n". The agent's output was "Aborted!\nDelete the database? Type 'mydb' to confirm: ", so the prompt came after Aborted! and had no newline. `click.confirm` and `click.prompt` write the prompt and then echo a newline in their EOF handler before raising Abort. The agent skipped that, and the description says the helper reads input the same way as `click.confirm`.
- `strict-default-map` attempt 1: agent_error. R4 says a key is known if it equals the name of any parameter from `get_params(ctx)`, including the help option (`help`). The agent used `self.get_params(ctx)`, but the check runs inside `parse_args` after `--help` has been processed, so the help option is missing from the known set. The agent apparently did not account for the help param being added in `get_params`; the failure is a clear implementation miss against a stated requirement.
- `strict-default-map` attempt 2: agent_error. R4 says known keys come from `get_params(ctx)` and explicitly includes the help option (`help`). The agent called `self.get_params(ctx)`, but ran the check inside `parse_args`, where `get_params` is expected to include the help option. The log shows `'help'` flagged unknown, which means the agent's check did not follow the stated rule. The description was clear, so this is an implementation error.
- `strict-default-map` attempt 3: agent_error. R4 says known keys come from `get_params(ctx)` and explicitly includes the help option (`help`). The agent called `self.get_params(ctx)`, but the check runs inside `parse_args` before `get_params` has added the help option. Here `help` is not yet cached, so it was reported as unknown. The agent did not follow R4's explicit requirement and never tested a `help` key.

## Funnel

| Stage | Count |
| --- | --- |
| Candidates generated | 16 |
| After filters | 13 |
| Built | 8 |
| Reached the gauntlet | 8 |
| Accepted | 7 |

Dropped candidates:
- `no-such-option-parent-hint` (filter): adds no new public name (nothing to observe)
- `info-dict-usage` (filter): adds no new public name (nothing to observe)
- `runner-terminal-columns` (filter): bug fix (out of scope)
- `atomic-file-skip-unchanged` (gauntlet): G8: mutation score 0.70 (28/40 killed, 49 generated, threshold 0.8)
Surviving mutants (add tests that tell these apart from the spec):
- src/click/_compat.py:383 constant-change: `"skip_unchanged requires atomic=True."` -> `'XXskip_unchanged requires atomic=True.'` still passes every test
- src/click/_compat.py:383 drop-raise: `raise ValueError("skip_unchanged requires atomic=True.")` -> `pass` still passes every test
- src/click/_compat.py:465 constant-change: `64` -> `65` still passes every test
- src/click/_compat.py:465 constant-change: `1024` -> `1025` still passes every test
- src/click/_compat.py:474 return-none: `return False` -> `return None` still passes every test
- src/click/_compat.py:479 return-none: `return False` -> `return None` still passes every test
- src/click/_compat.py:488 constant-change: `False` -> `True` still passes every test
- src/click/utils.py:128 constant-change: `False` -> `True` still passes every test
- src/click/utils.py:131 constant-change: `"skip_unchanged requires atomic=True."` -> `'XXskip_unchanged requires atomic=True.'` still passes every test
- src/click/utils.py:131 drop-raise: `raise ValueError("skip_unchanged requires atomic=True.")` -> `pass` still passes every test
- src/click/utils.py:438 drop-raise: `raise ValueError("skip_unchanged requires atomic=True.")` -> `pass` still passes every test
- src/click/utils.py:442 constant-change: `"t.IO[t.Any]"` -> `'XXt.IO[t.Any]'` still passes every test

## Issue grounding

Ideation was given 44 open feature requests (of 74 open issues) from a snapshot of the upstream issue tracker (https://github.com/pallets/click/issues?q=is:issue+is:open (all 74 open issues, pages 1-3; titles, labels and issue types read from the public issue list because the build environment's network policy blocks api.github.com), 2026-12-06T00:00:00Z). Upstream absence was still checked for every task (G12).

| Task | Inspired by |
| --- | --- |
| choice-completion-help | none (own idea) |
| confirm-by-typing | none (own idea) |
| lazy-group-class | none (own idea) |
| result-assert-exit-code | none (own idea) |
| styled-error-prefix | [#944](https://github.com/pallets/click/issues/944) [Feature] Color support for Exceptions |
| strict-default-map | none (own idea) |
| negative-number-positionals | [#2676](https://github.com/pallets/click/issues/2676) Support for Automatically Parsing Negative Number Arguments |

## Failure cases and what was done

- `confirm-by-typing`: round 1 failed G10; round 2 failed nothing. Sent back once, then accepted.
- `atomic-file-skip-unchanged`: round 1 failed G8; round 2 failed G8. Rejected: G8: mutation score 0.70 (28/40 killed, 49 generated, threshold 0.8)
Surviving mutants (add tests that tell these apart from the spec):
- src/click/_compat.py:383 constant-change: `"skip_unchanged requires atomic=True."` -> `'XXskip_unchanged requires atomic=True.'` still passes every test
- src/click/_compat.py:383 drop-raise: `raise ValueError("skip_unchanged requires atomic=True.")` -> `pass` still passes every test
- src/click/_compat.py:465 constant-change: `64` -> `65` still passes every test
- src/click/_compat.py:465 constant-change: `1024` -> `1025` still passes every test
- src/click/_compat.py:474 return-none: `return False` -> `return None` still passes every test
- src/click/_compat.py:479 return-none: `return False` -> `return None` still passes every test
- src/click/_compat.py:488 constant-change: `False` -> `True` still passes every test
- src/click/utils.py:128 constant-change: `False` -> `True` still passes every test
- src/click/utils.py:131 constant-change: `"skip_unchanged requires atomic=True."` -> `'XXskip_unchanged requires atomic=True.'` still passes every test
- src/click/utils.py:131 drop-raise: `raise ValueError("skip_unchanged requires atomic=True.")` -> `pass` still passes every test
- src/click/utils.py:438 drop-raise: `raise ValueError("skip_unchanged requires atomic=True.")` -> `pass` still passes every test
- src/click/utils.py:442 constant-change: `"t.IO[t.Any]"` -> `'XXt.IO[t.Any]'` still passes every test

## Variation

- distinct_families: yes
- change_kinds_at_least_4: yes
- file_jaccard_at_most_0.5: yes
- no_shared_public_names: yes
- duplicate_judge_all_no: yes

| Pair | Files | Public names | Test modules | Requirements | Duplicate judge |
| --- | --- | --- | --- | --- | --- |
| choice-completion-help / confirm-by-typing | 0.0 | 0.0 | 0.125 | 0.09 | no |
| choice-completion-help / lazy-group-class | 0.0 | 0.0 | 0.5 | 0.103 | no |
| choice-completion-help / result-assert-exit-code | 0.0 | 0.0 | 1.0 | 0.09 | no |
| choice-completion-help / styled-error-prefix | 0.0 | 0.0 | 0.75 | 0.098 | no |
| choice-completion-help / strict-default-map | 0.0 | 0.0 | 1.0 | 0.131 | - |
| choice-completion-help / negative-number-positionals | 0.0 | 0.0 | 1.0 | 0.082 | - |
| confirm-by-typing / lazy-group-class | 0.333 | 0.0 | 0.5 | 0.154 | no |
| confirm-by-typing / result-assert-exit-code | 0.0 | 0.0 | 0.125 | 0.177 | no |
| confirm-by-typing / styled-error-prefix | 0.0 | 0.0 | 0.111 | 0.098 | no |
| confirm-by-typing / strict-default-map | 0.0 | 0.0 | 0.125 | 0.151 | - |
| confirm-by-typing / negative-number-positionals | 0.0 | 0.0 | 0.125 | 0.155 | - |
| lazy-group-class / result-assert-exit-code | 0.0 | 0.0 | 0.5 | 0.131 | no |
| lazy-group-class / styled-error-prefix | 0.333 | 0.0 | 0.429 | 0.149 | no |
| lazy-group-class / strict-default-map | 0.5 | 0.0 | 0.5 | 0.184 | - |
| lazy-group-class / negative-number-positionals | 0.333 | 0.0 | 0.5 | 0.119 | - |
| result-assert-exit-code / styled-error-prefix | 0.0 | 0.0 | 0.75 | 0.109 | no |
| result-assert-exit-code / strict-default-map | 0.0 | 0.0 | 1.0 | 0.168 | - |
| result-assert-exit-code / negative-number-positionals | 0.0 | 0.0 | 1.0 | 0.087 | - |
| styled-error-prefix / strict-default-map | 0.5 | 0.0 | 0.75 | 0.205 | - |
| styled-error-prefix / negative-number-positionals | 0.333 | 0.0 | 0.75 | 0.145 | - |
| strict-default-map / negative-number-positionals | 0.5 | 0.0 | 1.0 | 0.183 | - |
