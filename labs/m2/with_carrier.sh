#!/usr/bin/env bash
# Run a command from labs/m2/solution with a private carrier mock on a spare port. Used by the checks.
set -u
here="$(cd "$(dirname "$0")" && pwd)"
lab="$here/../fde-lab"
port=8692
( cd "$lab" && exec uv run python -m mocks.carrier "$port" ) >/dev/null 2>&1 &
pid=$!; trap 'kill $pid 2>/dev/null' EXIT
for _ in $(seq 1 40); do curl -s "http://127.0.0.1:$port/health" >/dev/null 2>&1 && break; sleep 0.25; done
curl -s "http://127.0.0.1:$port/health" >/dev/null 2>&1 || { echo "SKIP with-carrier: the carrier mock did not start on $port"; exit 2; }
cd "$here/solution" && CARRIER_API="http://127.0.0.1:$port" uv run --project ../../fde-lab "$@"
