#!/usr/bin/env bash
# Run the module 14 check against a scratch copy of the starting files or the reference files, with the database, the
# sandbox API and the model endpoint started and stopped here. The check starts and stops its own copy of the page on 8600.
# Never touches labs/fde-lab/app or your deliverables.
# Usage: labs/m14/run_check.sh <start|solution> <core|replay|trace>
# Exit 0 pass, 1 fail, 2 cannot tell.
set -u
. "$(dirname "$0")/services.sh"
tree="${1:-solution}"; which="${2:-core}"
case "$tree" in start|solution) ;; *) echo "SKIP m14: first argument is start or solution"; exit 2;; esac
scratch="$(mktemp -d)"
cleanup() { stop_services; rm -rf "${scratch:?}"; }
trap cleanup EXIT
cp -R "$here/$tree/app" "$scratch/app"
# the optional parts need the page and the database, like the core: no separate branch
start_services || exit 2
cd "$lab" && env -i HOME="$HOME" PATH="$PATH" TERM=dumb LANG=C.UTF-8 uv run python scripts/check_m14.py "$which" --root "$scratch"
