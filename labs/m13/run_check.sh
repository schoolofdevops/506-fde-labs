#!/usr/bin/env bash
# Run the module 13 check against a scratch copy of the starting files or the reference files, with the database, the
# sandbox API and the model endpoint started and stopped here. No page is started.
# Never touches labs/fde-lab/app or your deliverables.
# Usage: labs/m13/run_check.sh <start|solution> <core|questionnaire|comparison>
# Exit 0 pass, 1 fail, 2 cannot tell.
set -u
. "$(dirname "$0")/services.sh"
tree="${1:-solution}"; which="${2:-core}"
case "$tree" in start|solution) ;; *) echo "SKIP m13: first argument is start or solution"; exit 2;; esac
scratch="$(mktemp -d)"
cleanup() { stop_services; rm -rf "${scratch:?}"; }
trap cleanup EXIT
cp -R "$here/$tree/app" "$scratch/app"
# the reference documents: what a learner would write (the starting tree has none)
if [ "$tree" = solution ]; then
  mkdir -p "$scratch/deliverables/support" && cp "$here/solution/work/"*.md "$scratch/deliverables/support/"
fi
# the optional parts read documents only: no services are needed
if [ "$which" != core ]; then
  cd "$lab" && env -i HOME="$HOME" PATH="$PATH" TERM=dumb LANG=C.UTF-8 uv run python scripts/check_m13.py "$which" --root "$scratch"
  exit $?
fi
start_services || exit 2
cd "$lab" && env -i HOME="$HOME" PATH="$PATH" TERM=dumb LANG=C.UTF-8 uv run python scripts/check_m13.py "$which" --root "$scratch"
