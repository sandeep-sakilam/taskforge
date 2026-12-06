# TaskForge make targets. `make check` is the local quality gate.
SHELL := /bin/bash
VENV ?= .venv
PY := $(VENV)/bin/python

.PHONY: help install check lint format-check typecheck test fmt e2e validate reproduce demo fresh-clone

help:
	@echo "make install       create .venv and install TaskForge with dev and harbor extras"
	@echo "make check         ruff lint, ruff format check, mypy strict, pytest (no Docker)"
	@echo "make e2e           Docker-marked end-to-end tests (needs Docker running)"
	@echo "make reproduce     regenerate tasks/ from the recorded runs and compare (no keys)"
	@echo "make validate      organiser nop/oracle Harbor runs on every task in tasks/ (Docker)"
	@echo "make fresh-clone   judge check: fresh clone, no .env, make reproduce + make validate"
	@echo "make demo          replay the first task of run click-8.5.1-r3 end to end (no keys, no Docker)"
	@echo "make fmt           apply ruff formatting and safe fixes"

$(PY):
	@if command -v uv >/dev/null 2>&1; then uv venv --python 3.12 $(VENV); \
	else python3 -m venv $(VENV); fi

install: $(PY)
	@if command -v uv >/dev/null 2>&1; then uv pip install --python $(PY) -q -e ".[dev,harbor,deck]"; \
	else $(PY) -m pip install -q -e ".[dev,harbor,deck]"; fi
	@touch $(VENV)/.installed

$(VENV)/.installed: pyproject.toml | $(PY)
	@$(MAKE) --no-print-directory install

check: lint format-check typecheck test

lint:
	$(PY) -m ruff check .

format-check:
	$(PY) -m ruff format --check .

typecheck:
	$(PY) -m mypy

test:
	$(PY) -m pytest -q

fmt:
	$(PY) -m ruff check --fix .
	$(PY) -m ruff format .

e2e:
	@docker info >/dev/null 2>&1 || { echo "Docker is not running"; exit 1; }
	$(PY) -m pytest -q -m docker tests

reproduce: $(VENV)/.installed
	$(PY) -m taskforge reproduce

validate: $(VENV)/.installed
	@docker info >/dev/null 2>&1 || { echo "Docker is not running"; exit 1; }
	$(PY) -m taskforge validate

demo: $(VENV)/.installed
	$(PY) -m taskforge demo --run-id click-8.5.1-r3

fresh-clone:
	scripts/check_fresh_clone.sh
