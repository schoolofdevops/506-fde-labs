#!/usr/bin/env bash
# Module 11 end-to-end run on a fresh Linux VM, with no interaction and no secrets.
#
# What it does, in order (all from the module 11 starting files):
#   1. starter checks         run_check.sh start core|mcp|replay   (the documented failures are expected)
#   2. the learner path       every command of the lab page in order, under its block id (c01..c29, o1..o8),
#                             applying the reference solution one edit at a time where the page asks for an edit
#   3. teardown               stops the services it started, docker compose down, make restore-m11
#   4. the machine checks     every entry of labs/m11/checks.json and labs/m11/optional.checks.json
#
# Needs: bash, python3, git, curl, jq, docker with the compose plugin (the daemon running), uv, make, nc.
# Needs ports 5460, 8600, 8610 and 8613 free. Starts the lab database with docker compose (project in labs/fde-lab).
# Sends no secrets: every command runs as  env -i HOME PATH TERM=dumb LANG=C.UTF-8  (plus DOCKER_HOST, XDG_RUNTIME_DIR
# and DOCKER_CONFIG only when they are already set, by name, so docker can find its daemon).
#
# Usage (from any folder, with a copy of the repository's labs/ tree next to it):
#     labs/m11/tools/cloud_run.sh [OUTPUT_DIR]          default OUTPUT_DIR: ./m11-cloud-out
# Output: OUTPUT_DIR/<block-id>.cmd   the command (or, for an edit, what was applied)
#         OUTPUT_DIR/<block-id>.out   its real output, stdout and stderr together
#         OUTPUT_DIR/<block-id>.exit  its exit code
#         OUTPUT_DIR/summary.txt      every block result, every check result with exit code, and the final verdict
# Exit 0 only when every block ended as expected and every check passed. Exit 1 on an unexpected result, 2 when it
# could not start (missing tool, busy port).
set -u

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
LABS="$(cd "$HERE/../.." && pwd)"
ROOT="$(cd "$LABS/.." && pwd)"
LAB="$LABS/fde-lab"
SOL="$LABS/m11/solution"
OUT="$(mkdir -p "${1:-./m11-cloud-out}" && cd "${1:-./m11-cloud-out}" && pwd)"
SUMMARY="$OUT/summary.txt"
FAILED=0
BGPIDS=()

: > "$SUMMARY"
say() { echo "$*" | tee -a "$SUMMARY"; }

# ---- the scrubbed environment ----------------------------------------------------------------------------------
SCRUB=(env -i HOME="$HOME" PATH="$PATH" TERM=dumb LANG=C.UTF-8)
for v in DOCKER_HOST XDG_RUNTIME_DIR DOCKER_CONFIG DOCKER_CONTEXT; do
  [ -n "${!v:-}" ] && SCRUB+=("$v=${!v}")
done

# ---- preflight ---------------------------------------------------------------------------------------------------
for t in bash python3 git curl jq docker uv make nc; do
  command -v "$t" >/dev/null 2>&1 || { say "SKIP m11-cloud: $t is not installed"; exit 2; }
done
"${SCRUB[@]}" docker compose version >/dev/null 2>&1 || { say "SKIP m11-cloud: docker compose is not available"; exit 2; }
"${SCRUB[@]}" docker info >/dev/null 2>&1 || { say "SKIP m11-cloud: the docker daemon is not running"; exit 2; }
for p in 5460 8600 8610 8613; do
  nc -z 127.0.0.1 "$p" 2>/dev/null && { say "SKIP m11-cloud: port $p is already in use"; exit 2; }
done
[ -d "$LAB/app" ] && [ -d "$SOL/app" ] || { say "SKIP m11-cloud: run this from a copy of the repository that has labs/fde-lab and labs/m11"; exit 2; }
say "m11 cloud run, $(date -u +%Y-%m-%dT%H:%M:%SZ), $(uname -sm), docker $("${SCRUB[@]}" docker version --format '{{.Server.Version}}' 2>/dev/null), uv $(uv --version | cut -d' ' -f2), python $("${SCRUB[@]}" bash -c "cd '$LAB' && uv run python --version" 2>/dev/null | cut -d' ' -f2)"

# ---- helpers -----------------------------------------------------------------------------------------------------
# B <id> <expected exit> [<regex the output must contain>]   the command comes from standard input (a quoted here-doc)
B() {
  local id="$1" want="$2" pat="${3:-}" cmd rc
  cmd="$(cat)"
  printf '%s\n' "$cmd" > "$OUT/$id.cmd"
  ( cd "$LAB" && "${SCRUB[@]}" bash -c "$cmd" ) > "$OUT/$id.out" 2>&1
  rc=$?
  echo "$rc" > "$OUT/$id.exit"
  local verdict=ok
  [ "$rc" = "$want" ] || verdict="UNEXPECTED exit $rc (wanted $want)"
  if [ -n "$pat" ] && ! grep -Eq -- "$pat" "$OUT/$id.out"; then verdict="$verdict; output lacks /$pat/"; fi
  [ "$verdict" = ok ] || FAILED=1
  say "block $id: exit $rc: $verdict"
}

# E <id> <description>   an edit made by hand on the page; the caller applies it right after this line
E() { printf '%s\n' "$2" > "$OUT/$1.cmd"; echo 0 > "$OUT/$1.exit"; printf 'applied: %s\n' "$2" > "$OUT/$1.out"; say "edit  $1: $2"; }

wait_for() {  # wait_for <url> <seconds>
  local n=$(( $2 * 4 ))
  for _ in $(seq 1 "$n"); do curl -s -o /dev/null "$1" 2>/dev/null && return 0; sleep 0.25; done
  return 1
}

start_bg() {  # start_bg <id> <make target>  : runs in its own process group, output to <id>.out
  local id="$1" target="$2"
  printf 'make %s\n' "$target" > "$OUT/$id.cmd"
  if command -v setsid >/dev/null 2>&1; then
    ( cd "$LAB" && exec setsid "${SCRUB[@]}" make "$target" ) > "$OUT/$id.out" 2>&1 &
  else
    ( cd "$LAB" && exec "${SCRUB[@]}" make "$target" ) > "$OUT/$id.out" 2>&1 &
  fi
  eval "PID_$id=$!"
  BGPIDS+=("$!")
  echo 0 > "$OUT/$id.exit"
}

stop_bg() {  # stop_bg <id>   stops only a process this script started
  local var="PID_$1" pid
  pid="${!var:-}"
  [ -n "$pid" ] || return 0
  kill -- "-$pid" 2>/dev/null || kill "$pid" 2>/dev/null
  for _ in $(seq 1 20); do kill -0 "$pid" 2>/dev/null || break; sleep 0.25; done
  kill -9 -- "-$pid" 2>/dev/null
  wait "$pid" 2>/dev/null
  eval "unset PID_$1"
}

cleanup() {
  stop_bg c06; stop_bg c04; stop_bg o_app
  ( cd "$LAB" && "${SCRUB[@]}" docker compose down ) >/dev/null 2>&1
}
trap cleanup EXIT

# ---- 1. the starter checks ---------------------------------------------------------------------------------------
say "== 1. starter checks (failures are expected here)"
for which in core mcp replay; do
  ( cd "$ROOT" && "$LABS/m11/run_check.sh" start "$which" ) > "$OUT/start-$which.out" 2>&1
  rc=$?; echo "$rc" > "$OUT/start-$which.exit"; echo "labs/m11/run_check.sh start $which" > "$OUT/start-$which.cmd"
  case "$which" in core) want="FAIL m11-actions: not yet right: tests, bounded, approval, once, conflict, audit";;
                   mcp) want="FAIL m11-mcp";; replay) want="FAIL m11-replay";; esac
  if [ "$rc" = 1 ] && grep -qF -- "$want" "$OUT/start-$which.out"; then say "starter $which: exit 1, as documented ($want)"
  else say "starter $which: UNEXPECTED exit $rc"; tail -3 "$OUT/start-$which.out" | tee -a "$SUMMARY"; FAILED=1; fi
done

# ---- 2. the learner path -----------------------------------------------------------------------------------------
say "== 2. the learner path, from the starting files"
B c01 0 'PASS restore-m11' <<'EOF'
make restore-m11
EOF
B c02 0 'migrated: app.approvals \(1 stale approval, apr-1\)' <<'EOF'
make m11-migrate
EOF
B c03 0 'Use the sandbox' <<'EOF'
uv run fde message support note-action
EOF
start_bg c04 m11-mocks
wait_for http://127.0.0.1:8610/health 90 && wait_for http://127.0.0.1:8613/health 90 || { say "FAIL m11-cloud: the mocks did not start"; tail -5 "$OUT/c04.out" | tee -a "$SUMMARY"; exit 1; }
B c05 0 'numbers add up: yes' <<'EOF'
uv run python -m app.connector sync --full
EOF
start_bg c06 m11-app
wait_for http://127.0.0.1:8600/tickets/TKT-48213 90 || { say "FAIL m11-cloud: the page did not start"; tail -5 "$OUT/c06.out" | tee -a "$SUMMARY"; exit 1; }

# Part A
B c07 0 'get_ticket  ticket_id' <<'EOF'
curl -s http://127.0.0.1:8600/api/tools | jq -r '.tools[] | "\(.name)  \(.arguments | keys | join(","))  \(.description)"'
EOF
B c08 0 'missed by the model.s path: nothing' <<'EOF'
uv run python -m app.actions compare TKT-48213
EOF
B c09 0 'missed by the model.s path: ev-documents-1' <<'EOF'
uv run python -m app.actions compare TKT-44021
EOF
B c10 1 'NOT ABOUT THIS TICKET' <<'EOF'
uv run python -m app.actions compare TKT-44005
EOF
B c11 1 '8 failed, 10 passed' <<'EOF'
uv run pytest app/tests/test_tools.py --tb=no
EOF
E e1 "app/actions/tools.py replaced by labs/m11/solution/app/actions/tools.py (the body of check_call)"
cp "$SOL/app/actions/tools.py" "$LAB/app/actions/tools.py"; sleep 3
B c12 0 '18 passed' <<'EOF'
uv run pytest app/tests/test_tools.py --tb=no
EOF
B c13 0 'REFUSED: get_entitlement may only look up TKT-44005' <<'EOF'
uv run python -m app.actions compare TKT-44005
EOF

# Part B
B c14 0 '"approval_id":null' <<'EOF'
for n in 1 2; do curl -s -X POST http://127.0.0.1:8600/api/actions/add_note -H 'Idempotency-Key: tomas-48213-a' -d @m11/note.json | jq -c '{note_id, approval_id}'; done
EOF
B c16 1 '7 failed, 8 passed' <<'EOF'
uv run pytest app/tests/test_approval.py --tb=no
EOF
E e2 "app/actions/approvals.py replaced by labs/m11/solution/app/actions/approvals.py (the body of check)"
cp "$SOL/app/actions/approvals.py" "$LAB/app/actions/approvals.py"; sleep 3
B c17 0 '15 passed' <<'EOF'
uv run pytest app/tests/test_approval.py --tb=no
EOF
B c18 0 'approval_required' <<'EOF'
curl -s -X POST http://127.0.0.1:8600/api/actions/add_note -H 'Idempotency-Key: tomas-48213-b' -d @m11/note.json | jq -c '.error'
EOF
B c19 0 'approval_invalid.*apr-1 expired' <<'EOF'
curl -s -X POST http://127.0.0.1:8600/api/actions/add_note -H 'Idempotency-Key: tomas-48377-a' -d @m11/stale-note.json | jq -c '.error'
EOF
B c20 0 '"approval_id":"apr-2","status":"pending"' <<'EOF'
curl -s -X POST http://127.0.0.1:8600/api/approvals -d @m11/note.json | jq -c '{approval_id, status, actor, expires_at}'
EOF
B c21 0 '"status":"approved","approved_by":"anjali"' <<'EOF'
curl -s -X POST http://127.0.0.1:8600/api/approvals/apr-2/approve -H 'X-Lab-User: anjali' | jq -c '{approval_id, status, approved_by}'
EOF
E e3 'm11/note.json: "approval_id": null changed to "approval_id": "apr-2"'
sed 's/"approval_id": null/"approval_id": "apr-2"/' "$LAB/m11/note.json" > "$LAB/m11/note.json.new" && mv "$LAB/m11/note.json.new" "$LAB/m11/note.json"
B c22 0 '"replayed":false,"error":null' <<'EOF'
curl -s -X POST http://127.0.0.1:8600/api/actions/add_note -H 'Idempotency-Key: tomas-48213-b' -d @m11/note.json | jq -c '{note_id, approval_id, replayed, error}'
EOF
B c23 0 'approval_invalid.*apr-2 is used' <<'EOF'
curl -s -X POST http://127.0.0.1:8600/api/actions/add_note -H 'Idempotency-Key: tomas-48213-b' -d @m11/note.json | jq -c '{note_id, approval_id, replayed, error}'
EOF
E e4 "app/actions/note.py: the body of previous() replaced by the reference body (already_there stays as it was)"
python3 - "$LAB/app/actions/note.py" "$SOL/app/actions/note.py" <<'PY'
import sys
mine, ref = sys.argv[1:3]
a, b = open(mine).read(), open(ref).read()
cut = lambda t: t[t.index("def previous"):t.index("def already_there")]
open(mine, "w").write(a.replace(cut(a), cut(b)))
PY
sleep 3
B c24 0 '"replayed":true' <<'EOF'
curl -s -X POST http://127.0.0.1:8600/api/actions/add_note -H 'Idempotency-Key: tomas-48213-b' -d @m11/note.json | jq -c '{note_id, approval_id, replayed, error}'
EOF
B c25 0 '3 notes on TKT-48213' <<'EOF'
uv run python -m app.actions notes TKT-48213
EOF
B c26 0 'replayed' <<'EOF'
uv run python -m app.actions audit TKT-48213
EOF
B c27 0 '55 passed' <<'EOF'
make m11-test
EOF
stop_bg c06
nc -z 127.0.0.1 8600 2>/dev/null && { say "FAIL m11-cloud: the page is still on 8600"; FAILED=1; }
B c28 0 'PASS m11-actions' <<'EOF'
make m11-check
EOF
say "core path: the app now differs from the reference only in already_there:"
diff -rq -x __pycache__ -x .pytest_cache -x '*.pyc' "$LAB/app" "$SOL/app" 2>&1 | tee -a "$SUMMARY"

# Optional: MCP
say "== optional: MCP"
B o1 2 'mcp_server.py does not exist yet' <<'EOF'
uv run --with mcp==2.4.1 python m11/mcp_try.py
EOF
E e5 "m11/mcp_server.py created from labs/m11/solution/work/mcp_server.py"
cp "$SOL/work/mcp_server.py" "$LAB/m11/mcp_server.py"
B o2 0 'add_note without an approval: error=True.*approval_required' <<'EOF'
uv run --with mcp==2.4.1 python m11/mcp_try.py
EOF
B o3 0 'PASS m11-mcp' <<'EOF'
uv run python scripts/check_m11.py mcp
EOF

# Optional: replay and repeated submit
say "== optional: stale approval and repeated submit"
start_bg o_app m11-app
wait_for http://127.0.0.1:8600/tickets/TKT-48213 90 || { say "FAIL m11-cloud: the page did not restart"; FAILED=1; }
B o4 0 'migrated: app.approvals \(1 stale approval, apr-1\)' <<'EOF'
make m11-migrate 2>&1 | tail -1
EOF
B o5 0 'approval_invalid.*apr-1 expired' <<'EOF'
curl -s -X POST http://127.0.0.1:8600/api/actions/add_note -H 'Idempotency-Key: tomas-48377-b' -d @m11/stale-note.json | jq -c .error
EOF
E e6 "m11/lost_answer.sh created from labs/m11/solution/work/lost_answer.sh"
cp "$SOL/work/lost_answer.sh" "$LAB/m11/lost_answer.sh"
B o6 0 '2 notes on TKT-48590' <<'EOF'
bash m11/lost_answer.sh tomas-48590-a
EOF
E e7 "app/actions/note.py: already_there() replaced by the reference body"
cp "$SOL/app/actions/note.py" "$LAB/app/actions/note.py"; sleep 3
B o7 0 '3 notes on TKT-48590' <<'EOF'
bash m11/lost_answer.sh tomas-48590-b
EOF
stop_bg o_app
B o8 0 'PASS m11-replay' <<'EOF'
uv run python scripts/check_m11.py replay
EOF
say "after the optional sections the app and the work files equal the reference:"
diff -rq -x __pycache__ -x .pytest_cache -x '*.pyc' "$LAB/app" "$SOL/app" 2>&1 | tee -a "$SUMMARY"
diff -rq -x __pycache__ "$LAB/m11" "$SOL/work" 2>&1 | tee -a "$SUMMARY"

# ---- 3. teardown --------------------------------------------------------------------------------------------------
say "== 3. teardown"
stop_bg c04
B c29 0 'Removed|Stopped' <<'EOF'
docker compose down
EOF
( cd "$LAB" && "${SCRUB[@]}" make restore-m11 ) > "$OUT/restore.out" 2>&1
say "restore-m11: $(tail -1 "$OUT/restore.out")"
for p in 5460 8600 8610 8613; do nc -z 127.0.0.1 "$p" 2>/dev/null && { say "FAIL m11-cloud: port $p is still busy"; FAILED=1; }; done

# ---- 4. the machine checks ----------------------------------------------------------------------------------------
say "== 4. checks.json and optional.checks.json (each run from the repository root)"
python3 - "$ROOT" "$OUT" "$LABS/m11/checks.json" "$LABS/m11/optional.checks.json" >> "$SUMMARY" <<'PY'
import json, os, re, subprocess, sys
root, out, *files = sys.argv[1:]
env = {"HOME": os.environ["HOME"], "PATH": os.environ["PATH"], "TERM": "dumb", "LANG": "C.UTF-8"}
for k in ("DOCKER_HOST", "XDG_RUNTIME_DIR", "DOCKER_CONFIG", "DOCKER_CONTEXT"):
    if os.environ.get(k):
        env[k] = os.environ[k]
bad = 0
for f in files:
    for c in json.load(open(f))["checks"]:
        p = subprocess.run(["bash", "-c", c["run"]], cwd=root, env=env, capture_output=True, text=True)
        text = p.stdout + p.stderr
        open(os.path.join(out, c["id"] + ".out"), "w").write(text)
        open(os.path.join(out, c["id"] + ".cmd"), "w").write(c["run"] + "\n")
        open(os.path.join(out, c["id"] + ".exit"), "w").write(f"{p.returncode}\n")
        a, ok = c["assert"], True
        if "contains" in a: ok = ok and a["contains"] in text
        if "matches" in a: ok = ok and re.search(a["matches"], text, re.M) is not None
        if "absent" in a: ok = ok and a["absent"] not in text
        bad += 0 if ok else 1
        print(f"check {'PASS' if ok else 'FAIL'} {c['id']} (exit {p.returncode}) [{os.path.basename(f)}]")
print(f"checks failed: {bad}")
sys.exit(1 if bad else 0)
PY
CHECKS_RC=$?
[ "$CHECKS_RC" = 0 ] || FAILED=1

if [ "$FAILED" = 0 ]; then say "PASS m11-cloud: every block ended as expected and every check passed"; exit 0; fi
say "FAIL m11-cloud: see the lines above marked UNEXPECTED, FAIL or lacks"
exit 1
