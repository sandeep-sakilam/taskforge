# Evidence

Run `zod-v4.5.4-r1` on https://github.com/colinhacks/zod at `v4.5.4` (`e8e206fa33ac5fe7ce20a2beb12d57b1cb3df653`).
Upstream head checked for absence: `main` @ `9758cb66f47e82328f80ca59974dad0707f9ed48`.
Full report: [`runs/zod-v4.5.4-r1/report/index.html`](runs/zod-v4.5.4-r1/report/index.html). Model cost of the run: $13.37.

## Tasks

| Task | Family | Change kind | nop | oracle | Repeats (nop / oracle) | Mutation | Decoys (score) | Upstream | Evidence |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| z.number().maxDecimals(n) check for decimal-place precision | number-checks | new-helper | 0.0 | 1.0 | 0.0, 0.0 / 1.0, 1.0, 1.0 | 0.85 (34/40) | R2 0.3871, R4 0.9677, R5 0.9677 | 0 pass | [number-max-decimals](tasks/zod-v4.5.4/number-max-decimals/evidence) |
| caseInsensitiveKeys option for z.object() | object-shapes | opt-in-behaviour | 0.0 | 1.0 | 0.0, 0.0 / 1.0, 1.0, 1.0 | 0.8 (32/40) | R1 0.9783, R4 0.8478, R8 0.8913 | 0 pass | [object-case-insensitive-keys](tasks/zod-v4.5.4/object-case-insensitive-keys/evidence) |

Every accepted task passed all required gates G1-G13:
G1 Build, G2 Baseline (nop), G3 Oracle, G4 Repeatability, G5 Fail for the right reason, G6 Tamper, G7 Network off, G8 Mutation, G9 Decoys, G10 Traceability, G11 Leak, G12 Upstream absence, G13 Scope.

## Difficulty calibration (G14, diagnostic)

Each task was attempted 3 times by an independent solver that saw only `instruction.md`; each attempt was graded through Harbor with the task's own verifier. Model cost of the calibration: $1.06.

| Task | Solver | Solved | Rewards | Difficulty |
| --- | --- | --- | --- | --- |
| number-max-decimals | claude-sonnet-5-5 (medium) | 3/3 | 1.0, 1.0, 1.0 | easy |
| object-case-insensitive-keys | claude-sonnet-5-5 (medium) | 3/3 | 1.0, 1.0, 1.0 | easy |

Failed attempts, triaged:
- None.

## Funnel

| Stage | Count |
| --- | --- |
| Candidates generated | 16 |
| After filters | 13 |
| Built | 3 |
| Reached the gauntlet | 2 |
| Accepted | 2 |

Dropped candidates:
- `object-pick-omit-enum-mask` (filter): adds no new public name (nothing to observe)
- `openapi-discriminator-emission` (filter): adds no new public name (nothing to observe)
- `parse-abort-early` (filter): already exists upstream: ['abortEarly']
- `json-schema-sort-object-keys` (gauntlet): json-schema-sort-object-keys: implementation and tests still disagree after 3 rounds

## Failure cases and what was done

- `object-case-insensitive-keys`: round 1 failed G13; round 2 failed nothing. Sent back once, then accepted.
- `json-schema-sort-object-keys`: Rejected: json-schema-sort-object-keys: implementation and tests still disagree after 3 rounds

## Variation

- distinct_families: yes
- change_kinds_at_least_4: yes
- file_jaccard_at_most_0.5: yes
- no_shared_public_names: yes
- duplicate_judge_all_no: yes

| Pair | Files | Public names | Test modules | Requirements | Duplicate judge |
| --- | --- | --- | --- | --- | --- |
| number-max-decimals / object-case-insensitive-keys | 0.0 | 0.0 | 0.0 | 0.158 | no |
