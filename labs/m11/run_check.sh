#!/usr/bin/env bash
# Run the module 11 check against a scratch copy of the starting files or the reference files, with the database, the
# sandbox API and the model endpoint started and stopped here, and the page started by the check itself.
# Never touches labs/fde-lab/app or your m11 folder.
# Usage: labs/m11/run_check.sh <start|solution> <core|mcp|replay>
# Exit 0 pass, 1 fail, 2 cannot tell.
set -u
. "$(dirname "$0")/services.sh"
tree="${1:-solution}"; which="${2:-core}"
case "$tree" in start|solution) ;; *) echo "SKIP m11: first argument is start or solution"; exit 2;; esac
scratch="$(mktemp -d)"
cleanup() { stop_services; rm -rf "${scratch:?}"; }
trap cleanup EXIT
cp -R "$here/$tree/app" "$scratch/app" && cp -R "$here/$tree/work" "$scratch/m11"
start_services || exit 2
cd "$lab" && env -i HOME="$HOME" PATH="$PATH" TERM=dumb LANG=C.UTF-8 uv run python scripts/check_m11.py "$which" --root "$scratch"
