#!/usr/bin/env bash
# Run the module 22 check against a scratch copy of the starting files or the reference files, with the database, the
# sandbox ticketing API, the carrier API and the model endpoint started and stopped here. The check starts and stops its own copy of the
# page on 8600. Never touches labs/fde-lab/app or your deliverables. In both cases the scratch copy holds the two profiles as a learner has
# them after Part B (the reference profiles): what differs between the trees is only the function the learner writes in Part D.
# Usage: labs/m22/run_check.sh <start|solution> <core|proposal|wording>
# Exit 0 pass, 1 fail, 2 cannot tell.
set -u
. "$(dirname "$0")/services.sh"
tree="${1:-solution}"; which="${2:-core}"
case "$tree" in start|solution) ;; *) echo "SKIP m22: first argument is start or solution"; exit 2;; esac
if [ "$which" = wording ]; then
  # the wording check needs no service and no scratch app: it copies the reference proposal into its own temp folder (same for both trees)
  cd "$lab" && exec env -i HOME="$HOME" PATH="$PATH" TERM=dumb LANG=C.UTF-8 uv run python scripts/check_m22.py wording --root "$here/solution"
fi
scratch="$(mktemp -d)"
cleanup() { stop_services; rm -rf "${scratch:?}"; }
trap cleanup EXIT
cp -R "$here/$tree/app" "$scratch/app"
# the labelled cases of module 12 are part of what is released, so the scratch copy has them too (never the held-out set)
mkdir -p "$scratch/evals" && cp -R "$here/../m12/solution/work/dev" "$scratch/evals/dev" && cp -R "$here/../m12/solution/work/regression" "$scratch/evals/regression"
# the files the learner writes: the reference ones, for either tree
cp -R "$here/solution/deliverables" "$scratch/deliverables"
start_services || exit 2
cd "$lab" && env -i HOME="$HOME" PATH="$PATH" TERM=dumb LANG=C.UTF-8 uv run python scripts/check_m22.py "$which" --root "$scratch"
