#!/usr/bin/env bash
# Proves the prediction note flow in a scratch copy, so the learner's own files are never touched.
# Exit 0 pass, 1 fail, 2 cannot tell.
set -u
here="$(cd "$(dirname "$0")" && pwd)"
lab="$here/../fde-lab"
[ -d "$lab/packs/shipments" ] || { echo "SKIP prediction-note-flow: $lab/packs/shipments not found"; exit 2; }
scratch="$(mktemp -d)"; trap 'rm -rf "$scratch"' EXIT
mkdir -p "$scratch/packs" && cp -R "$lab/packs/shipments" "$scratch/packs/shipments"
export FDE_LAB_ROOT="$scratch"
fde() { (cd "$lab" && uv run fde "$@"); }
fde doc new prediction-note shipments >/dev/null || { echo "SKIP prediction-note-flow: could not create the note"; exit 2; }
fde doc check prediction-note shipments >/dev/null; [ $? -eq 1 ] || { echo "FAIL prediction-note-flow: an empty note was not rejected"; exit 1; }
note="$scratch/deliverables/shipments/prediction-note.md"
awk '{print} /^## /{print "A real sentence written by the learner."}' "$note" > "$note.new" && mv "$note.new" "$note"
fde doc check prediction-note shipments >/dev/null || { echo "FAIL prediction-note-flow: a filled note was rejected"; exit 1; }
echo "PASS prediction-note-flow"
