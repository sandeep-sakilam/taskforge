# Working rules for TaskForge build sessions

`SPEC.md` is the single source of truth. Read `CLAUDE.md`, `SPEC.md` and `PROGRESS.md` at the start of every session.

## Start of every session

1. Read this file, `SPEC.md` and `PROGRESS.md`.
2. Check for open branches and PRs (`git branch -a`, `gh api repos/sandeep-sakilam/taskforge/pulls`).
3. If a functionality is in progress or waiting to merge, finish and merge it before anything new.
4. Then take the next unchecked item in the backlog in `PROGRESS.md`.

## Git workflow (mandatory for every functionality)

1. Start from an up-to-date `main` and create one feature branch for one functionality only (e.g. `feat/f08-test-writer`).
2. Implement the functionality with its tests on that branch. Nothing else goes on it.
3. Run the local quality gate (`make check`), then open a PR to `main` (REST: `gh api repos/{owner}/{repo}/pulls`; `gh pr` is blocked in cloud sessions) describing what changed and how it was tested.
4. Merge locally, never with GitHub's merge button: `git checkout main && git merge --no-ff <branch>`, then `git push origin main`. Delete the local branch. The remote branch stays (the proxy refuses remote deletions); Sandeep cleans those up.
5. Only then start the next functionality. At most one open feature branch at any moment.

## Commit identity (every commit, including merges)

- Author and committer: `Sandeep Sakilam <sakilamsandeep@gmail.com>`.
- `git config user.name "Sandeep Sakilam"` and `git config user.email "sakilamsandeep@gmail.com"`.
- Check on every PR: `git log --format='%an <%ae> | %cn <%ce>' main..HEAD`.

## No AI-assistant mentions in commit or PR text

- No commit title or message, merge message, PR title or PR description may mention the AI coding assistant used to build this repository (by product or model name), and no co-author trailers, "generated with" footers or session links.
- Check before every push: `git log --format='%B' main..HEAD | grep -i claude` must return nothing. Check PR text before opening it and after any edit.
- Describe model-layer commits by role ("model backend", "Anthropic API backend", "agent CLI backend").
- This covers commit and PR text only: `docs/TECHNICAL.md` must still declare every tool and model.

## Quality and judge path

- `make check` (ruff lint, ruff format check, mypy strict on `taskforge/`, pytest without Docker) must pass before every PR.
- `make e2e` must pass for anything touching Docker or Harbor.
- `make reproduce` and `make validate` must keep working with no keys. After every merge from F09 on, a fresh clone with no `.env` must pass both for every committed task.
- Never hand-edit a generated task. If it ever happens, log it in `MANUAL_FIXES.md` and change the pipeline.

## Decisions and secrets

- Don't stop to ask. Pick the option most consistent with the design principles and organiser rules, add one line to `DECISIONS.md` (date, question, choice, reason), and continue.
- Real model calls only through the pipeline's model layer (`TASKFORGE_LLM_API_KEY`, within `TASKFORGE_BUDGET_USD`). Never read or set `ANTHROPIC_API_KEY` in pipeline code.
- Never commit secrets. Every key is listed in `.env.example`.
- Harbor facts are confirmed from the installed `harbor==0.25.*` and recorded in `docs/HARBOR_NOTES.md`.

## Definition of done (each functionality)

Code and tests; `make check` green; `make e2e` green where Docker/Harbor is touched; docs updated; `PROGRESS.md` ticked in the same PR; PR opened, merged locally into `main`, pushed, local branch deleted.
