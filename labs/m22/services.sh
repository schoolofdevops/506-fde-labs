# Sourced by the module 22 check scripts. Starts the lab database (5460), the sandbox ticketing API (8610), the carrier API (8611) and the
# model endpoint with recorded answers (8613), and stops them again. Not for learners to run.
# Needs ports 5460, 8610, 8611 and 8613 free (exit 2 otherwise).
here="$(cd "$(dirname "${BASH_SOURCE[0]:-$0}")" && pwd)"
lab="$here/../fde-lab"

port_open() { (exec 3<>"/dev/tcp/127.0.0.1/$1") 2>/dev/null; }

start_services() {
  for p in 5460 8610 8611 8613; do
    if port_open "$p"; then
      echo "SKIP m22: port $p is already in use. Stop your own copy of the service first (make db-down, or Ctrl+C in the terminal that runs it)."
      return 2
    fi
  done
  SVC_TMP="$(mktemp -d)"
  ( cd "$lab" && docker compose up -d --wait --wait-timeout 90 postgres ) >"$SVC_TMP/db.out" 2>&1 || {
    echo "SKIP m22: the lab database did not start"; tail -3 "$SVC_TMP/db.out"; stop_services; return 2; }
  ( cd "$lab" && exec env -i HOME="$HOME" PATH="$PATH" TERM=dumb LANG=C.UTF-8 TICKETING_LOG_FILE="$SVC_TMP/ticketing.log" \
      MODEL_LOG_FILE="$SVC_TMP/model.log" uv run python -m mocks.run ticketing carrier model ) >"$SVC_TMP/mocks.out" 2>&1 &
  MPID=$!
  for _ in $(seq 1 80); do
    curl -s http://127.0.0.1:8610/health >/dev/null 2>&1 && curl -s http://127.0.0.1:8611/health >/dev/null 2>&1 \
      && curl -s http://127.0.0.1:8613/health >/dev/null 2>&1 && return 0
    sleep 0.25
  done
  echo "SKIP m22: the sandbox ticketing API, the carrier API or the model endpoint did not start"
  stop_services
  return 2
}

stop_services() {
  [ -n "${MPID:-}" ] && { kill "$MPID" 2>/dev/null; wait "$MPID" 2>/dev/null; }
  ( cd "$lab" && docker compose down ) >/dev/null 2>&1
  [ -n "${SVC_TMP:-}" ] && rm -rf "${SVC_TMP:?}"
  return 0
}
