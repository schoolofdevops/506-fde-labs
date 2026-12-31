#!/usr/bin/env bash
# Proves the three notes flow in a scratch copy: empty rejected, reference accepted, a reply with a promise rejected.
# Exit 0 pass, 1 fail, 2 cannot tell.
set -u
here="$(cd "$(dirname "$0")" && pwd)"
lab="$here/../fde-lab"
[ -d "$lab/packs/shipments/docs" ] || { echo "SKIP notes-flow: $lab/packs/shipments/docs not found"; exit 2; }
scratch="$(mktemp -d)"; trap 'rm -rf "$scratch"' EXIT
mkdir -p "$scratch/packs" && cp -R "$lab/packs/shipments" "$scratch/packs/shipments"
export FDE_LAB_ROOT="$scratch"
fde() { (cd "$lab" && uv run fde "$@"); }
out="$scratch/deliverables/shipments"
for kind in recap engineering-note scope-reply; do
  fde doc new "$kind" shipments >/dev/null || { echo "SKIP notes-flow: could not create $kind"; exit 2; }
  fde doc check "$kind" shipments >/dev/null; [ $? -eq 1 ] || { echo "FAIL notes-flow: an empty $kind was not rejected"; exit 1; }
done
fde unlock shipments recap-examples >/dev/null; [ $? -eq 1 ] || { echo "FAIL notes-flow: the examples were shown before the recap was written"; exit 1; }
cp "$here/bad/scope-reply.md" "$out/scope-reply.md"
fde doc check scope-reply shipments | grep -q "delivery date" || { echo "FAIL notes-flow: a reply that promises a date was not rejected"; exit 1; }
for kind in recap engineering-note scope-reply; do
  cp "$here/solution/$kind.md" "$out/$kind.md"
  fde doc check "$kind" shipments >/dev/null || { echo "FAIL notes-flow: the reference $kind was rejected"; exit 1; }
done
fde unlock shipments recap-examples | grep -q "Why it is strong" || { echo "FAIL notes-flow: the examples did not unlock"; exit 1; }
echo "PASS notes-flow"
