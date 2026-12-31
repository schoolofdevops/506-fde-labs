#!/usr/bin/env bash
# Proves the optional sections: the API really differs from its notes in the three documented ways, an empty gap note
# is refused and the reference passes; the credential list is compared with what the code does. Exit 0 pass, 1 fail, 2 cannot tell.
set -u
. "$(dirname "$0")/services.sh"
scratch="$(mktemp -d)"
trap 'stop_services; rm -rf "$scratch"' EXIT
mkdir -p "$scratch/packs" "$scratch/deliverables/support" && cp -R "$lab/packs/support" "$scratch/packs/support"
export FDE_LAB_ROOT="$scratch"
start_services || exit 2
auth="Authorization: Bearer lab-sandbox-token-not-real"
n="$(curl -s -H "$auth" 'http://127.0.0.1:8610/tickets?limit=500' | jq '.items | length')"
[ "$n" = "50" ] || { echo "FAIL m7-gaps-flow: limit=500 returned $n tickets, expected 50"; exit 1; }
curl -s -H "$auth" http://127.0.0.1:8610/tickets/TKT-48213 | jq -e 'has("modified_at") and (has("updated_at") | not)' >/dev/null || { echo "FAIL m7-gaps-flow: the field names are not as documented"; exit 1; }
(cd "$lab" && uv run fde fault ticketing rate_limit) >/dev/null || { echo "FAIL m7-gaps-flow: could not switch the throttle on"; exit 1; }
curl -s -D - -o /dev/null -H "$auth" http://127.0.0.1:8610/tickets/TKT-48213 | grep -qi '^retry-after: 1' || { echo "FAIL m7-gaps-flow: no 429 with Retry-After"; exit 1; }
run() { (cd "$lab" && uv run python scripts/check_m7.py "$@" | tail -1); }
(cd "$lab" && uv run fde doc new api-gaps support >/dev/null && uv run fde doc new credential-list support >/dev/null)
[ "$(run gaps)" = "FAIL m7-gaps: missing or empty: Page size, Field name, Error response" ] || { echo "FAIL m7-gaps-flow: an empty gap note was not refused"; exit 1; }
cp "$here/solution/api-gaps.md" "$scratch/deliverables/support/"
[ "$(run gaps)" = "PASS m7-gaps" ] || { echo "FAIL m7-gaps-flow: the reference gap note did not pass"; exit 1; }
cp "$here/solution/credential-list.md" "$scratch/deliverables/support/"
[ "$(run credentials)" = "PASS m7-credentials" ] || { echo "FAIL m7-gaps-flow: the reference credential list did not pass"; exit 1; }
sed -i.bak 's/| DATABASE_URL | no |/| DATABASE_URL | yes |/' "$scratch/deliverables/support/credential-list.md"
run credentials | grep -q "FAIL m7-credentials: DATABASE_URL: used in code says yes, but the code says no" || { echo "FAIL m7-gaps-flow: a wrong 'used in code' answer was accepted"; exit 1; }
echo "PASS m7-gaps-flow"
