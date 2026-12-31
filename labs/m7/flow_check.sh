#!/usr/bin/env bash
# Proves the module 7 core flow in a scratch copy of the documents, with the sandbox API and the app running:
# the stale README and missing documents fail the check, a diagram that does not draw its boundaries fails it,
# and the reference work passes it. Exit 0 pass, 1 fail, 2 cannot tell.
set -u
. "$(dirname "$0")/services.sh"
scratch="$(mktemp -d)"
trap 'stop_services; rm -rf "$scratch"' EXIT
mkdir -p "$scratch/packs" "$scratch/deliverables/support" && cp -R "$lab/packs/support" "$scratch/packs/support"
export FDE_LAB_ROOT="$scratch"
start_services || exit 2
check() { (cd "$lab" && uv run python scripts/check_m7.py core --readme "$1"); }
out="$(check "$here/start/app/README.md")"; code=$?
[ $code -eq 1 ] && echo "$out" | tail -1 | grep -q "not yet right: readme, data-flow, record" || { echo "FAIL m7-flow: the stale README and missing documents were not refused"; exit 1; }
cp "$here/solution/environment-record.md" "$scratch/deliverables/support/"
sed 's/Ticketing system (the customer.s sandbox)/Somewhere else/' "$here/solution/data-flow.md" > "$scratch/deliverables/support/data-flow.md"
out="$(check "$here/solution/app/README.md")"; code=$?
[ $code -eq 1 ] && echo "$out" | grep -q "FAIL data-flow .*Ticketing system" || { echo "FAIL m7-flow: a diagram that does not draw its boundaries was accepted"; exit 1; }
cp "$here/solution/data-flow.md" "$scratch/deliverables/support/"
out="$(check "$here/solution/app/README.md")"; code=$?
[ $code -eq 0 ] && [ "$(echo "$out" | tail -1)" = "PASS m7-environment" ] || { echo "FAIL m7-flow: the reference work did not pass"; echo "$out"; exit 1; }
echo "PASS m7-flow"
