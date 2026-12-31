# Sourced by the module 23 check scripts. Starts the practice ERP of customer pack three (8612) and stops it again. Not for learners to run.
# Needs port 8612 free (exit 2 otherwise). Module 23 needs no database, no page and no model endpoint.
here="$(cd "$(dirname "${BASH_SOURCE[0]:-$0}")" && pwd)"
lab="$here/../fde-lab"

port_open() { (exec 3<>"/dev/tcp/127.0.0.1/$1") 2>/dev/null; }

start_services() {
  if port_open 8612; then
    echo "SKIP m23: port 8612 is already in use. Stop your own copy of the ERP first (Ctrl+C in the terminal that runs make m23-mocks)."
    return 2
  fi
  SVC_TMP="$(mktemp -d)"
  ( cd "$lab" && exec env -i HOME="$HOME" PATH="$PATH" TERM=dumb LANG=C.UTF-8 uv run python -m mocks.run erp ) >"$SVC_TMP/mocks.out" 2>&1 &
  MPID=$!
  for _ in $(seq 1 80); do
    curl -s http://127.0.0.1:8612/health >/dev/null 2>&1 && return 0
    sleep 0.25
  done
  echo "SKIP m23: the practice ERP did not start"
  stop_services
  return 2
}

stop_services() {
  [ -n "${MPID:-}" ] && { kill "$MPID" 2>/dev/null; wait "$MPID" 2>/dev/null; }
  [ -n "${SVC_TMP:-}" ] && rm -rf "${SVC_TMP:?}"
  return 0
}
