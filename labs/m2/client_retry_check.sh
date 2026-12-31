#!/usr/bin/env bash
# The supplied carrier client must return every event even when one page answers 429 first.
# Starts its own carrier mock on a spare port. Exit 0 pass, 1 fail, 2 cannot tell.
set -u
here="$(cd "$(dirname "$0")" && pwd)"
lab="$here/../fde-lab"
port=8691
cd "$lab" || { echo "SKIP client-retry: $lab not found"; exit 2; }
uv run python -m mocks.carrier "$port" >/dev/null 2>&1 &
pid=$!; trap 'kill $pid 2>/dev/null' EXIT
for _ in $(seq 1 40); do curl -s "http://127.0.0.1:$port/health" >/dev/null 2>&1 && break; sleep 0.25; done
curl -s "http://127.0.0.1:$port/health" >/dev/null 2>&1 || { echo "SKIP client-retry: the carrier mock did not start on $port"; exit 2; }
curl -s -X POST -H 'content-type: application/json' -d '{"fault":"rate_limit"}' "http://127.0.0.1:$port/_lab/fault" >/dev/null
code=$(curl -s -o /dev/null -w '%{http_code}' "http://127.0.0.1:$port/events")
[ "$code" = "429" ] || { echo "FAIL client-retry: the fault did not produce a 429 (got $code)"; exit 1; }
curl -s -X POST -H 'content-type: application/json' -d '{"fault":"rate_limit"}' "http://127.0.0.1:$port/_lab/fault" >/dev/null
n=$(cd ../m2/solution && CARRIER_API="http://127.0.0.1:$port" uv run --project ../../fde-lab python -c "import carrier_client as c; print(len(c.fetch_events()))")
[ "$n" = "107" ] || { echo "FAIL client-retry: the client returned $n events, expected 107"; exit 1; }
echo "PASS client-retry"
