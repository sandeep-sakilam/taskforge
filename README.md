# TaskForge

TaskForge turns a real open-source repository into realistic, verified feature-development tasks for evaluating AI coding systems, packaged for Harbor 0.25.
Every task ships only if automatic checks prove it is valid (fails before, passes after, breaks nothing), its tests are strong, and the feature is new upstream.

Built for Track 1 (Coding Task Factory) of the Innodata AI Hackathon 2026. Pilot repository: `pallets/click` at `8.5.1`.
See `SPEC.md` for the full design. Build status is in `PROGRESS.md`.

## Checking the tasks (no keys needed)

```bash
make reproduce   # regenerate every task in tasks/ from its recorded run and compare byte for byte
make validate    # Docker + Harbor: the organisers' nop and oracle commands on every task
```

`make validate` runs, for each task folder, exactly
`harbor run -p <task_dir> -a nop -k 1 -o <out_dir> --no-delete -y` (reward must be 0.0) and the
same with `-a oracle` (reward must be 1.0), then prints a table. Job folders go to `jobs/validate/`.

To check exactly what a judge gets, run both in a fresh clone with no `.env` and no keys:

```bash
scripts/check_fresh_clone.sh            # clones this checkout's committed HEAD into a temp folder
```

It prints a summary (install, reproduce, validate: PASS or FAIL) and exits non-zero on any
failure. `SKIP_VALIDATE=1` skips the Docker part; `KEEP=1` keeps the clone. Behind a
TLS-intercepting proxy, pass its CA as `TASKFORGE_EXTRA_CA_FILE` (the only setting it keeps).

## What Sandeep must provide

- Model access for the real run: an Anthropic API key from the event's credits, set as `TASKFORGE_LLM_API_KEY` in the session environment, or a logged-in coding-agent CLI.
- Registering on Hack2skill and creating the team before 6 Dec, 11:59 PM IST.
- Keeping the GitHub repo public, allowing direct pushes to `main`, turning off the email-privacy push block, and verifying the email on the account.
- Adding the organiser files (participant guide `.docx`, idea deck template `.pptx`, any example task) to `docs/organizer/` unchanged.
- Running `make validate` once on his own machine with Docker Desktop, as a judge would.
- Recording and uploading the demo video, completing the idea deck in PowerPoint, and making the submission on the Participant Dashboard.
