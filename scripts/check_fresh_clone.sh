#!/usr/bin/env bash
# Judge check: clone TaskForge into a temporary folder with no .env and no keys, then run
# `make reproduce` (byte-identical regeneration from the committed replay cache) and
# `make validate` (the organiser's harbor nop/oracle runs on every committed task).
#
# Usage: scripts/check_fresh_clone.sh [REPO] [REF]
#   REPO  path or URL to clone (default: this checkout; its committed HEAD is what is tested)
#   REF   branch, tag or commit to check out (default: the clone's default HEAD)
# Environment:
#   KEEP=1                    keep the temporary clone afterwards
#   SKIP_VALIDATE=1           only run make reproduce (no Docker)
#   TASKFORGE_EXTRA_CA_FILE   optional, passed through: an extra CA certificate for image
#                             builds behind a TLS-intercepting proxy. Every other TASKFORGE_*
#                             variable is removed.
set -uo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
REPO="${1:-$HERE}"
REF="${2:-}"
WORK="$(mktemp -d "${TMPDIR:-/tmp}/taskforge-fresh.XXXXXX")"
LOG="$WORK/logs"
mkdir -p "$LOG"
cleanup() { [ "${KEEP:-0}" = 1 ] || rm -rf "$WORK"; }
trap cleanup EXIT

say() { printf '[fresh-clone] %s\n' "$*"; }

say "cloning $REPO into $WORK/taskforge"
git clone -q "$REPO" "$WORK/taskforge" || { say "clone failed"; exit 1; }
cd "$WORK/taskforge" || exit 1
if [ -n "$REF" ]; then git checkout -q "$REF" || { say "no such ref: $REF"; exit 1; }; fi
COMMIT="$(git rev-parse HEAD)"
if [ -e .env ]; then say "a .env is committed: refusing"; exit 1; fi

# Run with no keys: keep only the optional CA file from the caller's TASKFORGE_* settings.
CLEAN_ENV=(env)
for var in $(compgen -e | grep '^TASKFORGE_' || true); do CLEAN_ENV+=(-u "$var"); done
CLEAN_ENV+=(-u ANTHROPIC_API_KEY)
if [ -n "${TASKFORGE_EXTRA_CA_FILE:-}" ]; then
  CLEAN_ENV+=("TASKFORGE_EXTRA_CA_FILE=$TASKFORGE_EXTRA_CA_FILE")
fi

step() {
  local name="$1"; shift
  local start=$SECONDS
  say "running $name (log: $LOG/$name.log)"
  "${CLEAN_ENV[@]}" "$@" > "$LOG/$name.log" 2>&1
  local rc=$?
  eval "RC_${name//-/_}=$rc; SEC_${name//-/_}=$((SECONDS - start))"
  tail -n 15 "$LOG/$name.log"
  return $rc
}

step install make install
step reproduce make reproduce
RC_validate=skipped; SEC_validate=0
if [ "${SKIP_VALIDATE:-0}" != 1 ]; then step validate make validate; fi

result() { [ "$1" = 0 ] && echo PASS || { [ "$1" = skipped ] && echo SKIPPED || echo "FAIL (exit $1)"; }; }
TASKS=$(find tasks -mindepth 3 -maxdepth 3 -name task.toml 2>/dev/null | wc -l)
echo
echo "== TaskForge fresh-clone check =="
echo "source:    $REPO"
echo "commit:    $COMMIT"
echo "tasks:     $TASKS"
echo ".env:      none (keys unset)"
echo "install:   $(result "$RC_install") (${SEC_install}s)"
echo "reproduce: $(result "$RC_reproduce") (${SEC_reproduce}s)"
echo "validate:  $(result "$RC_validate") (${SEC_validate}s)"
[ "${KEEP:-0}" = 1 ] && echo "clone kept at $WORK"
if [ "$RC_install" = 0 ] && [ "$RC_reproduce" = 0 ] && { [ "$RC_validate" = 0 ] || [ "$RC_validate" = skipped ]; }; then
  echo "overall:   PASS"; exit 0
fi
echo "overall:   FAIL"; exit 1
