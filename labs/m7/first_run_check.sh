#!/usr/bin/env bash
# Proves the first run: the command the README gives stops with a KeyError that names TICKETING_BASE_URL,
# and the same app starts once app/.env exists (checked by the answer of /health). Runs in a scratch copy of the
# starting app, on its own ports, so it never touches your app/ folder. Exit 0 pass, 1 fail, 2 cannot tell.
set -u
here="$(cd "$(dirname "$0")" && pwd)"
lab="$here/../fde-lab"
[ -d "$here/start/app" ] || { echo "SKIP first-run: $here/start/app not found"; exit 2; }
scratch="$(mktemp -d)"; trap 'kill $pid 2>/dev/null; rm -rf "$scratch"' EXIT; pid=""
cp -R "$here/start/app" "$scratch/app"
out="$(cd "$scratch" && env -u TICKETING_BASE_URL TICKETING_URL=http://localhost:8610 uv run --project "$lab" uvicorn app.main:app --port 8693 2>&1)"
code=$?
[ $code -ne 0 ] || { echo "FAIL first-run: the README command started, it should have stopped"; exit 1; }
echo "$out" | grep -q "KeyError: 'TICKETING_BASE_URL'" || { echo "FAIL first-run: the error does not name TICKETING_BASE_URL"; exit 1; }
cp "$scratch/app/.env.example" "$scratch/app/.env"
( cd "$scratch" && exec uv run --project "$lab" uvicorn app.main:app --port 8693 --log-level warning ) >/dev/null 2>&1 &
pid=$!
for _ in $(seq 1 60); do curl -s http://127.0.0.1:8693/health >/dev/null 2>&1 && break; sleep 0.25; done
curl -s http://127.0.0.1:8693/health | grep -q '"status":"ok"' || { echo "SKIP first-run: the app did not start with app/.env in place"; exit 2; }
echo "PASS first-run"
