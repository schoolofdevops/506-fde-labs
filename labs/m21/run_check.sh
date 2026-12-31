#!/usr/bin/env bash
# Run the module 21 check against a scratch copy of the starting files or the reference files, with the database, the
# sandbox API and the model endpoint started and stopped here. The check starts and stops its own copy of the page on 8600.
# Never touches labs/fde-lab/app or your deliverables. For the starting files the scratch copy holds the starter runbook and the
# starting ownership rows, as a learner has them after the first two commands of Part C and Part D.
# Usage: labs/m21/run_check.sh <start|solution> <core|plan|grant>
# Exit 0 pass, 1 fail, 2 cannot tell.
set -u
. "$(dirname "$0")/services.sh"
tree="${1:-solution}"; which="${2:-core}"
case "$tree" in start|solution) ;; *) echo "SKIP m21: first argument is start or solution"; exit 2;; esac
scratch="$(mktemp -d)"
cleanup() { stop_services; rm -rf "${scratch:?}"; }
trap cleanup EXIT
cp -R "$here/$tree/app" "$scratch/app"
# the labelled cases of module 12 are part of what is released, so the scratch copy has them too (never the held-out set)
mkdir -p "$scratch/evals" && cp -R "$here/../m12/solution/work/dev" "$scratch/evals/dev" && cp -R "$here/../m12/solution/work/regression" "$scratch/evals/regression"
# the files the learner writes (the reference ones for the solution tree) are part of the check
if [ -d "$here/$tree/deliverables" ]; then
  cp -R "$here/$tree/deliverables" "$scratch/deliverables"
else
  mkdir -p "$scratch/deliverables/support"
  cp "$lab/packs/support/docs/runbook.template.md" "$scratch/deliverables/support/runbook.md"
  cp "$scratch/app/handover/ownership.default.toml" "$scratch/deliverables/support/ownership.toml"
fi
start_services || exit 2
cd "$lab" && env -i HOME="$HOME" PATH="$PATH" TERM=dumb LANG=C.UTF-8 uv run python scripts/check_m21.py "$which" --root "$scratch"
