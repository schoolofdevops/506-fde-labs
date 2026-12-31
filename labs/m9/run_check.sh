#!/usr/bin/env bash
# Run the module 9 check against a scratch copy of the starting files or the reference files, with the database and
# the sandbox API started and stopped here, and the page started by the check itself. Never touches labs/fde-lab/app or your m9 folder.
# Usage: labs/m9/run_check.sh <start|solution> <core|assistant|demo|embed>
# Exit 0 pass, 1 fail, 2 cannot tell.
set -u
. "$(dirname "$0")/services.sh"
tree="${1:-solution}"; which="${2:-core}"
case "$tree" in start|solution) ;; *) echo "SKIP m9: first argument is start or solution"; exit 2;; esac
scratch="$(mktemp -d)"
cleanup() { stop_services; rm -rf "$scratch"; }
trap cleanup EXIT
cp -R "$here/$tree/app" "$scratch/app" && cp -R "$here/$tree/work" "$scratch/m9"
start_services || exit 2
cd "$lab" && env -i HOME="$HOME" PATH="$PATH" TERM=dumb LANG=C.UTF-8 uv run python scripts/check_m9.py "$which" --root "$scratch"
