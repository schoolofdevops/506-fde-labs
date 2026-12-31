# Sourced by the module 7 check scripts. Starts the sandbox ticketing API (8610) and the inherited app (8600) with
# placeholder settings, and stops them again. Not for learners to run.
here="$(cd "$(dirname "${BASH_SOURCE[0]:-$0}")" && pwd)"
lab="$here/../fde-lab"

start_services() {
  for p in 8600 8610; do
    if curl -s "http://127.0.0.1:$p/health" >/dev/null 2>&1; then
      echo "SKIP m7: port $p is already in use. Stop your own copy of the service first."
      return 2
    fi
  done
  ( cd "$lab" && exec uv run python -m mocks.ticketing 8610 ) >/dev/null 2>&1 &
  TPID=$!
  ( cd "$lab" && TICKETING_BASE_URL=http://127.0.0.1:8610 TICKETING_API_TOKEN=lab-sandbox-token-not-real exec uv run uvicorn app.main:app --port 8600 --log-level warning ) >/dev/null 2>&1 &
  APID=$!
  for _ in $(seq 1 60); do
    curl -s http://127.0.0.1:8610/health >/dev/null 2>&1 && curl -s http://127.0.0.1:8600/health >/dev/null 2>&1 && return 0
    sleep 0.25
  done
  echo "SKIP m7: the sandbox API and the app did not start"
  stop_services
  return 2
}

stop_services() {
  kill "${APID:-}" "${TPID:-}" 2>/dev/null
  wait "${APID:-}" "${TPID:-}" 2>/dev/null
  return 0
}
