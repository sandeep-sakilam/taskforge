# Decision log

One line per decision: date, question, choice, reason.

- 2026-12-05 | Organiser files (guide .docx, deck .pptx, example task) were not attached to the build session; what goes in `docs/organizer/`? | A README placeholder only; Sandeep adds the files unchanged; the format follows SPEC.md and the installed Harbor 0.25.0 until an example task appears. | Can't invent organiser files; the guide's rules are already quoted in SPEC.md.
- 2026-12-05 | Which build backend and lint/type tool versions? | hatchling; ruff 0.8.6 and mypy 1.14.1 pinned in the `dev` extra; Python 3.12 venv via `uv` (falls back to `python3 -m venv`). | Pinned tools keep `make check` stable across machines.
- 2026-12-05 | Docker builds in the build session go through a TLS-intercepting proxy; how to build images? | Images accept an optional extra CA only when `TASKFORGE_EXTRA_CA_FILE` is set (a `.crt` dropped into the build context, gitignored); with nothing set the build is the plain public one judges run. The pipeline image itself is built in CI. | Keeps judge-facing Dockerfiles plain while letting this session build them.
