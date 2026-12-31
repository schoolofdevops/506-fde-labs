#!/usr/bin/env bash
# Run the module 23 check against a scratch copy of the starting files or the reference files, with the practice ERP started and stopped here.
# Never touches labs/fde-lab/app or your deliverables. The scratch copy of the starting files has no learner files (no profile, no acceptance test,
# no plan), so the starting run fails for exactly the reasons the lab shows; the scratch copy of the reference files holds the reference ones.
# Usage: labs/m23/run_check.sh <start|solution> <core|optional|refusals>
# Exit 0 pass, 1 fail, 2 cannot tell.
set -u
. "$(dirname "$0")/services.sh"
tree="${1:-solution}"; which="${2:-core}"
case "$tree" in start|solution) ;; *) echo "SKIP m23: first argument is start or solution"; exit 2;; esac
case "$which" in core|optional|refusals) ;; *) echo "SKIP m23: second argument is core, optional or refusals"; exit 2;; esac
scratch="$(mktemp -d)"
cleanup() { stop_services; rm -rf "${scratch:?}"; }
trap cleanup EXIT
cp -R "$here/$tree/app" "$scratch/app"
mkdir -p "$scratch/packs" && cp -R "$lab/packs/purchasing" "$scratch/packs/purchasing"
# the files the learner writes: the reference ones for the solution tree, none for the starting tree (the optional and refusals checks always
# use the reference ones: they are about the optional files and the refusals, not about the start)
if [ "$tree" = solution ] || [ "$which" != core ]; then cp -R "$here/solution/deliverables" "$scratch/deliverables"; fi
if [ "$which" != refusals ]; then start_services || exit 2; fi
cd "$lab" && env -i HOME="$HOME" PATH="$PATH" TERM=dumb LANG=C.UTF-8 uv run python scripts/check_m23.py "$which" --root "$scratch"
