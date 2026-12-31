#!/usr/bin/env bash
# Run the module 25 check against a scratch copy of the starting files or the reference files. Nothing is started: module 25 needs no service.
# Never touches labs/fde-lab/app, your deliverables or your var/. The scratch copy of the starting files has the starting app and nothing you write (no test
# of your own, no explanation, no plan, no clock record), so the starting run fails for exactly the reasons the lab shows; the scratch copy of the reference
# files has the reference app, the reference documents and a clock record made by running timer start and timer stop.
# Usage: labs/m25/run_check.sh <start|solution> <core|optional|refusals>
# Exit 0 pass, 1 fail, 2 cannot tell.
set -u
. "$(dirname "$0")/services.sh"
tree="${1:-solution}"; which="${2:-core}"
case "$tree" in start|solution) ;; *) echo "SKIP m25: first argument is start or solution"; exit 2;; esac
case "$which" in core|optional|refusals) ;; *) echo "SKIP m25: second argument is core, optional or refusals"; exit 2;; esac
scratch="$(mktemp -d)"
cleanup() { rm -rf "${scratch:?}"; }
trap cleanup EXIT
scrub() { env -i HOME="$HOME" PATH="$PATH" TERM=dumb LANG=C.UTF-8 "$@"; }
mkdir -p "$scratch/packs"
cp -R "$here/$tree/app" "$scratch/app"
cp -R "$lab/packs/purchasing" "$scratch/packs/purchasing"
# the engagement of module 23 is not what this module's learner writes: the reference files stand in for it
cp -R "$here/../m23/solution/deliverables" "$scratch/deliverables"
# the files the learner writes: the reference ones for the solution tree and for the optional and refusals checks, none for the starting tree
if [ "$tree" = solution ] || [ "$which" != core ]; then
  cp "$here"/solution/deliverables/purchasing/*.md "$scratch/deliverables/purchasing/"
  cp "$here/solution/app/tests/test_exercise_mine.py" "$scratch/app/tests/test_exercise_mine.py"
fi
run_here() { ( cd "$scratch" && scrub env PYTHONPATH="$scratch:$lab" FDE_LAB_ROOT="$scratch" PYTHONDONTWRITEBYTECODE=1 uv run --project "$lab" "$@" ); }
# a clock record made the way the lab makes it, in the scratch folder
if [ "$tree" = solution ] && [ "$which" = core ]; then
  run_here python -m app.interview timer start >/dev/null && run_here python -m app.interview timer stop >/dev/null \
    || { echo "SKIP m25: the clock could not be started in the scratch copy"; exit 2; }
fi
# the interview log of the optional role-play: five questions asked of the buyer's card with the kit's own command
if [ "$which" = optional ]; then
  ( cd "$lab" && scrub env PYTHONDONTWRITEBYTECODE=1 uv run python scripts/check_m25.py seed-log --root "$scratch" >/dev/null ) \
    || { echo "SKIP m25: fde ask failed in the scratch copy"; exit 2; }
fi
cd "$lab" && scrub uv run python scripts/check_m25.py "$which" --root "$scratch"
