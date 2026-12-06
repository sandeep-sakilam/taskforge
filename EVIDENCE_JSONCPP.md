# Evidence

Run `jsoncpp-1.9.8-r2` on https://github.com/open-source-parsers/jsoncpp at `1.9.8` (`8519b8381f3c741ad1421f88237b1deda0b11412`).
Upstream head checked for absence: `master` @ `93acc7b155048f1a66c43235cc205519f1e7a6ea`.
Full report: [`runs/jsoncpp-1.9.8-r2/report/index.html`](runs/jsoncpp-1.9.8-r2/report/index.html). Model cost of the run: $8.60.

## Tasks

| Task | Family | Change kind | nop | oracle | Repeats (nop / oracle) | Mutation | Decoys (score) | Upstream | Evidence |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Value::applyMergePatch implementing RFC 7396 JSON Merge Patch | value-modification | new-helper | 0.0 | 1.0 | 0.0, 0.0 / 1.0, 1.0, 1.0 | 1.0 (9/9) | R2 0.9444, R4 0.6944, R7 0.9444 | 0 pass | [merge-patch](tasks/jsoncpp-1.9.8/merge-patch/evidence) |
| Json::JsonParseError exception and parseStringOrThrow helper | error-reporting | new-class | 0.0 | 1.0 | 0.0, 0.0 / 1.0, 1.0, 1.0 | 1.0 (8/8) | R2 0.4688, R4 0.7812, R7 0.9688 | 0 pass | [parse-or-throw](tasks/jsoncpp-1.9.8/parse-or-throw/evidence) |

Every accepted task passed all required gates G1-G13:
G1 Build, G2 Baseline (nop), G3 Oracle, G4 Repeatability, G5 Fail for the right reason, G6 Tamper, G7 Network off, G8 Mutation, G9 Decoys, G10 Traceability, G11 Leak, G12 Upstream absence, G13 Scope.

## Difficulty calibration (G14, diagnostic)

Each task was attempted 3 times by an independent solver that saw only `instruction.md`; each attempt was graded through Harbor with the task's own verifier. Model cost of the calibration: $0.25.

| Task | Solver | Solved | Rewards | Difficulty |
| --- | --- | --- | --- | --- |
| merge-patch | claude-sonnet-5-5 (medium) | 3/3 | 1.0, 1.0, 1.0 | easy |
| parse-or-throw | claude-sonnet-5-5 (medium) | 3/3 | 1.0, 1.0, 1.0 | easy |

Failed attempts, triaged:
- None.

## Funnel

| Stage | Count |
| --- | --- |
| Candidates generated | 16 |
| After filters | 16 |
| Built | 2 |
| Reached the gauntlet | 2 |
| Accepted | 2 |

Dropped candidates:

## Failure cases and what was done

- `parse-or-throw`: round 1 failed G9; round 2 failed nothing. Sent back once, then accepted.

## Variation

- distinct_families: yes
- change_kinds_at_least_4: yes
- file_jaccard_at_most_0.5: yes
- no_shared_public_names: yes
- duplicate_judge_all_no: yes

| Pair | Files | Public names | Test modules | Requirements | Duplicate judge |
| --- | --- | --- | --- | --- | --- |
| merge-patch / parse-or-throw | 0.0 | 0.0 | 1.0 | 0.128 | no |
