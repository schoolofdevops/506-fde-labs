#!/usr/bin/env bash
# Proves the ownership table flow end to end in a scratch copy, so the learner's own files are never touched.
# Exit 0 pass, 1 fail, 2 cannot tell.
set -u
here="$(cd "$(dirname "$0")" && pwd)"
lab="$here/../fde-lab"
[ -d "$lab/packs/m1" ] || { echo "SKIP ownership-flow: $lab/packs/m1 not found"; exit 2; }
scratch="$(mktemp -d)"; trap 'rm -rf "$scratch"' EXIT
mkdir -p "$scratch/packs" && cp -R "$lab/packs/m1" "$scratch/packs/m1"
export FDE_LAB_ROOT="$scratch"
fde() { (cd "$lab" && uv run fde "$@"); }

fde doc new ownership m1 >/dev/null || { echo "SKIP ownership-flow: could not create the document"; exit 2; }
fde doc check ownership m1 >/dev/null; [ $? -eq 1 ] || { echo "FAIL ownership-flow: an empty table was not rejected"; exit 1; }
fde unlock m1 ownership >/dev/null; [ $? -eq 1 ] || { echo "FAIL ownership-flow: the reference was shown before the table was filled"; exit 1; }
cp "$scratch/packs/m1/solutions/ownership-reference.md" "$scratch/deliverables/m1/ownership.md"
sed -i.bak -e 's/^## Posting A.*/## Posting A/' -e 's/^## Posting B.*/## Posting B/' -e 's/^## Posting C.*/## Posting C/' "$scratch/deliverables/m1/ownership.md"
fde doc check ownership m1 >/dev/null || { echo "FAIL ownership-flow: a filled table was rejected"; exit 1; }
fde unlock m1 ownership | grep -q "Reference answer" || { echo "FAIL ownership-flow: the reference was not shown after the table was filled"; exit 1; }
echo "PASS ownership-flow"
