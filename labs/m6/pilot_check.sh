#!/usr/bin/env bash
# Proves the module 6 flow in a scratch copy: the start table is refused, the CEO view ranks autonomous resolution first,
# the discovery view does not, an agreement that promises a percentage is rejected, the reference passes, and the check ends PASS.
# Exit 0 pass, 1 fail, 2 cannot tell.
set -u
here="$(cd "$(dirname "$0")" && pwd)"
lab="$here/../fde-lab"
[ -d "$lab/packs/support/docs" ] || { echo "SKIP pilot-flow: $lab/packs/support/docs not found"; exit 2; }
scratch="$(mktemp -d)"; trap 'rm -rf "$scratch"' EXIT
mkdir -p "$scratch/packs" "$scratch/m6" && cp -R "$lab/packs/support" "$scratch/packs/support"
export FDE_LAB_ROOT="$scratch"
run() { (cd "$lab" && uv run "$@"); }
score() { run python scripts/score_options.py "$scratch/m6/options.csv"; }
cp "$here/start/options.csv" "$scratch/m6/options.csv"
score >/dev/null; [ $? -eq 1 ] || { echo "FAIL pilot-flow: the start table with an empty row was not refused"; exit 1; }
cp "$here/solution/options-ceo.csv" "$scratch/m6/options.csv"
score | sed -n 2p | grep -q "autonomous resolution" || { echo "FAIL pilot-flow: the CEO view does not rank autonomous resolution first"; exit 1; }
cp "$here/solution/options.csv" "$scratch/m6/options.csv"
score | sed -n 2p | grep -q "better search interface" || { echo "FAIL pilot-flow: the discovery view does not rank the search interface first"; exit 1; }
run fde doc new pilot-agreement support >/dev/null || { echo "SKIP pilot-flow: could not create the agreement"; exit 2; }
run fde doc check pilot-agreement support >/dev/null; [ $? -eq 1 ] || { echo "FAIL pilot-flow: an empty agreement was not rejected"; exit 1; }
cp "$here/bad/pilot-agreement.md" "$scratch/deliverables/support/pilot-agreement.md"
run fde doc check pilot-agreement support | grep -q "percentage of tickets" || { echo "FAIL pilot-flow: a promise of a percentage was not rejected"; exit 1; }
cp "$here/solution/pilot-agreement.md" "$scratch/deliverables/support/pilot-agreement.md"
run fde doc check pilot-agreement support >/dev/null || { echo "FAIL pilot-flow: the reference agreement was rejected"; exit 1; }
run python scripts/check_m6.py "$scratch/m6" | tail -1 | grep -q "^PASS m6-pilot$" || { echo "FAIL pilot-flow: the combined check did not pass"; exit 1; }
echo "PASS pilot-flow"
