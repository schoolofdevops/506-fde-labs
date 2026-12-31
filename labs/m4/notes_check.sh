#!/usr/bin/env bash
# Proves the module 4 flow in a scratch copy: empty documents rejected, the reference interview and notes accepted,
# notes that name one ticket only rejected. Exit 0 pass, 1 fail, 2 cannot tell.
set -u
here="$(cd "$(dirname "$0")" && pwd)"
lab="$here/../fde-lab"
[ -d "$lab/packs/support/docs" ] || { echo "SKIP notes-flow: $lab/packs/support/docs not found"; exit 2; }
scratch="$(mktemp -d)"; trap 'rm -rf "$scratch"' EXIT
mkdir -p "$scratch/packs" && cp -R "$lab/packs/support" "$scratch/packs/support"
export FDE_LAB_ROOT="$scratch"
fde() { (cd "$lab" && uv run fde "$@"); }
out="$scratch/deliverables/support"
for kind in stakeholder-map discovery-notes; do
  fde doc new "$kind" support >/dev/null || { echo "SKIP notes-flow: could not create $kind"; exit 2; }
  fde doc check "$kind" support >/dev/null; [ $? -eq 1 ] || { echo "FAIL notes-flow: an empty $kind was not rejected"; exit 1; }
done
(cd "$lab" && uv run python scripts/check_m4.py >/dev/null); [ $? -eq 2 ] || { echo "FAIL notes-flow: the check ran before any interview"; exit 1; }
while IFS='|' read -r who q; do fde ask support "$who" "$q" >/dev/null || { echo "SKIP notes-flow: fde ask failed"; exit 2; }; done <<'Q'
anjali|What does the CEO want exactly?
anjali|Where does the 50 percent figure come from?
anjali|Why Friday? Is there a deadline behind it?
tomas|Which systems do you open for one ticket?
tomas|How many minutes do you spend copying evidence for one ticket?
kenji|What can you give us access to this week?
farah|Are some runbooks or customer records restricted?
dmitri|Does any other customer want something similar?
Q
cp "$here/bad/discovery-notes.md" "$out/discovery-notes.md"
cp "$here/solution/stakeholder-map.md" "$out/stakeholder-map.md"
(cd "$lab" && uv run python scripts/check_m4.py) | grep -q "FAIL examples" || { echo "FAIL notes-flow: notes that name one ticket were not rejected"; exit 1; }
for kind in stakeholder-map discovery-notes; do
  cp "$here/solution/$kind.md" "$out/$kind.md"
  fde doc check "$kind" support >/dev/null || { echo "FAIL notes-flow: the reference $kind was rejected"; exit 1; }
done
(cd "$lab" && uv run python scripts/check_m4.py) | tail -1 | grep -q "^PASS m4-discovery" || { echo "FAIL notes-flow: the reference work did not pass"; exit 1; }
echo "PASS notes-flow"
