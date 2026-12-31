#!/usr/bin/env bash
# Run the module 12 check against a scratch copy of the starting files or the reference files, with the database, the
# sandbox API and the model endpoint started and stopped here. The harness is a command line: no page is started.
# Never touches labs/fde-lab/app or your evals folder.
# Usage: labs/m12/run_check.sh <start|solution> <core|review|holdout>
# Exit 0 pass, 1 fail, 2 cannot tell.
set -u
. "$(dirname "$0")/services.sh"
tree="${1:-solution}"; which="${2:-core}"
case "$tree" in start|solution) ;; *) echo "SKIP m12: first argument is start or solution"; exit 2;; esac
scratch="$(mktemp -d)"
cleanup() { stop_services; rm -rf "${scratch:?}"; }
trap cleanup EXIT
cp -R "$here/$tree/app" "$scratch/app" && cp -R "$here/$tree/work" "$scratch/evals"
# the optional review: the reference solution has taken the reviewer's decision into a second version of the dev set
if [ "$which" = review ] && [ "$tree" = solution ]; then
  mkdir -p "$scratch/evals/dev/v2" && cp "$here/optional/dev-v2.jsonl" "$scratch/evals/dev/v2/cases.jsonl"
fi
start_services || exit 2
cd "$lab" && env -i HOME="$HOME" PATH="$PATH" TERM=dumb LANG=C.UTF-8 uv run python scripts/check_m12.py "$which" --root "$scratch"
