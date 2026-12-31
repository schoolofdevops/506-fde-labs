#!/usr/bin/env bash
# The sandbox stores a note and the answer is lost. Then the same request is sent again.
# Run from labs/fde-lab/ with the mocks, the database and the page running:  bash m11/lost_answer.sh <key>
set -u
key="${1:?give an idempotency key, such as tomas-48590-a}"
api=http://127.0.0.1:8600/api
note='{"ticket_id": "TKT-48590", "body": "Overage explained to the customer. No refund was promised."}'

apr=$(curl -s -X POST $api/approvals -d "$note" | jq -r .approval_id)
curl -s -X POST $api/approvals/$apr/approve -H 'X-Lab-User: anjali' | jq -c '{approval_id, status}'
send="$(jq -c --arg apr "$apr" '. + {approval_id: $apr}' <<<"$note")"

uv run fde fault ticketing drop_next_response
echo "first try:"
curl -s -X POST $api/actions/add_note -H "Idempotency-Key: $key" -d "$send" | jq -c .
echo "second try, same key:"
curl -s -X POST $api/actions/add_note -H "Idempotency-Key: $key" -d "$send" | jq -c '{note_id, replayed, error}'
uv run python -m app.actions notes TKT-48590
