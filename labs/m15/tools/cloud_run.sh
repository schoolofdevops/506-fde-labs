#!/usr/bin/env bash
# Module 15 end-to-end run on a fresh Linux VM, with no interaction and no secrets.
#
# What it does, in order (all from the module 15 starting files):
#   1. starter checks         run_check.sh start core   (the documented failures are expected)
#   2. the learner path       every command of the lab page in order, under its block id (c01..c26, e1, o1..o8),
#                             applying the reference solution one edit at a time where the page asks for an edit
#   3. teardown               stops the services it started, docker compose down, make restore-m15
#   4. the machine checks     every entry of labs/m15/checks.json and labs/m15/optional.checks.json
#
# Needs: bash, python3, git, curl, jq, docker with the compose plugin (the daemon running), uv, make, nc.
# Needs ports 5460, 8600, 8610 and 8613 free. Starts the lab database with docker compose (project in labs/fde-lab).
# Sends no secrets: every command runs as  env -i HOME PATH TERM=dumb LANG=C.UTF-8  (plus DOCKER_HOST, XDG_RUNTIME_DIR,
# DOCKER_CONFIG and DOCKER_CONTEXT only when they are already set, by name, so docker can find its daemon).
#
# Usage (from any folder, with a copy of the repository's labs/ tree next to it):
#     labs/m15/tools/cloud_run.sh [OUTPUT_DIR]          default OUTPUT_DIR: ./m15-cloud-out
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
SOL="$LABS/m15/solution"
OUT="$(mkdir -p "${1:-./m15-cloud-out}" && cd "${1:-./m15-cloud-out}" && pwd)"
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
  command -v "$t" >/dev/null 2>&1 || { say "SKIP m15-cloud: $t is not installed"; exit 2; }
done
"${SCRUB[@]}" docker compose version >/dev/null 2>&1 || { say "SKIP m15-cloud: docker compose is not available"; exit 2; }
"${SCRUB[@]}" docker info >/dev/null 2>&1 || { say "SKIP m15-cloud: the docker daemon is not running"; exit 2; }
for p in 5460 8600 8610 8613; do
  nc -z 127.0.0.1 "$p" 2>/dev/null && { say "SKIP m15-cloud: port $p is already in use"; exit 2; }
done
[ -d "$LAB/app" ] && [ -d "$SOL/app" ] || { say "SKIP m15-cloud: run this from a copy of the repository that has labs/fde-lab and labs/m15"; exit 2; }
say "m15 cloud run, $(date -u +%Y-%m-%dT%H:%M:%SZ), $(uname -sm), docker $("${SCRUB[@]}" docker version --format '{{.Server.Version}}' 2>/dev/null), uv $(uv --version | cut -d' ' -f2), python $("${SCRUB[@]}" bash -c "cd '$LAB' && uv run python --version" 2>/dev/null | cut -d' ' -f2)"

# ---- helpers -----------------------------------------------------------------------------------------------------
# B <id> <expected exit> [<regex the output must contain>]   the command comes from standard input (a quoted here-doc)
B() {
  local id="$1" want="$2" pat="${3:-}" cmd rc
  cmd="$(cat)"
  local t0=$SECONDS
  printf '%s\n' "$cmd" > "$OUT/$id.cmd"
  ( cd "$LAB" && "${SCRUB[@]}" bash -c "$cmd" ) > "$OUT/$id.out" 2>&1
  rc=$?
  echo "$rc" > "$OUT/$id.exit"; echo $(( SECONDS - t0 )) > "$OUT/$id.sec"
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
  stop_bg c05
  stop_bg c04
  ( cd "$LAB" && "${SCRUB[@]}" docker compose down ) >/dev/null 2>&1
}
trap cleanup EXIT

# ---- 1. the starter checks ---------------------------------------------------------------------------------------
say "== 1. starter checks (failures are expected here)"
( cd "$ROOT" && "$LABS/m15/run_check.sh" start core ) > "$OUT/start-core.out" 2>&1
rc=$?; echo "$rc" > "$OUT/start-core.exit"; echo "labs/m15/run_check.sh start core" > "$OUT/start-core.cmd"
want="FAIL m15-release: not yet right: tests, gate, shadow, opt-in, rollback"
if [ "$rc" = 1 ] && grep -qF -- "$want" "$OUT/start-core.out"; then say "starter core: exit 1, as documented ($want)"
else say "starter core: UNEXPECTED exit $rc"; tail -3 "$OUT/start-core.out" | tee -a "$SUMMARY"; FAILED=1; fi

# ---- 2. the learner path -----------------------------------------------------------------------------------------
say "== 2. the learner path, from the starting files"
B c01 0 'PASS restore-m15' <<'EOF'
make restore-m15
EOF
B c02 0 'migrated: app.release_state' <<'EOF'
make m15-migrate
EOF
B c03 0 'tests, and the evaluation' <<'EOF'
uv run fde message support staged-release
EOF
start_bg c04 m15-mocks
wait_for http://127.0.0.1:8610/health 90 && wait_for http://127.0.0.1:8613/health 90 || { say "FAIL m15-cloud: the mocks did not start"; tail -5 "$OUT/c04.out" | tee -a "$SUMMARY"; exit 1; }
start_bg c05 m15-app
wait_for http://127.0.0.1:8600/health 90 || { say "FAIL m15-cloud: the page did not start"; tail -5 "$OUT/c05.out" | tee -a "$SUMMARY"; exit 1; }
B c06 0 'numbers add up: yes' <<'EOF'
uv run python -m app.connector sync --full
EOF

# Part A: a gate before any exposure
B c07 1 'no passing release gate' <<'EOF'
uv run python -m app.release stage shadow
EOF
B c08 1 'FAIL release-gate' <<'EOF'
uv run python -m app.release gate
EOF
B c09 1 '6 failed, 5 passed' <<'EOF'
uv run pytest app/tests/test_release_rules.py --tb=no
EOF
E e1 "app/release/rules.py replaced by labs/m15/solution/app/release/rules.py (the two function bodies)"
cp "$SOL/app/release/rules.py" "$LAB/app/release/rules.py"
sleep 3   # the page reloads when a file under app/ changes
B c10 0 '11 passed' <<'EOF'
uv run pytest app/tests/test_release_rules.py --tb=no
EOF
B c11 0 'PASS release-gate' <<'EOF'
uv run python -m app.release gate
EOF
B c12 0 'stage is now shadow' <<'EOF'
uv run python -m app.release stage shadow
EOF

# Part B: shadow, a small group, a trigger, a rollback
B c13 0 'runs stored by the release log \(expected 7\)' <<'EOF'
uv run python -m app.release traffic --as tomas
EOF
B c14 0 'assist not shown' <<'EOF'
uv run python -m app.release peek TKT-48213 --as tomas
EOF
B c15 0 'graded against the labelled cases' <<'EOF'
uv run python -m app.release shadow
EOF
B c16 0 'added tomas' <<'EOF'
uv run python -m app.release cohort add tomas
EOF
B c17 0 'stage is now opt_in' <<'EOF'
uv run python -m app.release stage opt_in
EOF
B c18 0 'assist shown' <<'EOF'
uv run python -m app.release peek TKT-48213 --as tomas
EOF
B c19 0 'assist not shown' <<'EOF'
uv run python -m app.release peek TKT-48213 --as anjali
EOF
B c20 0 '' <<'EOF'
uv run fde fault model slow_ms:1500
EOF
B c21 0 'runs stored by the release log' <<'EOF'
uv run python -m app.release traffic --as tomas
EOF
B c22 1 'FAIL release-watch' <<'EOF'
uv run python -m app.release watch
EOF
B c23 0 'rolled back: stage opt_in -> replay' <<'EOF'
uv run python -m app.release rollback --reason "the p95 time of the assist step went over the limit"
EOF
B c24 0 'evidence panel shown, assist not shown' <<'EOF'
uv run python -m app.release peek TKT-48213 --as tomas
EOF
say "core path: the files now equal the reference (the check below needs port 8600, so the page is stopped first):"
stop_bg c05
B c25 0 'PASS m15-release' <<'EOF'
make m15-check
EOF
diff -rq -x __pycache__ -x .pytest_cache -x '*.pyc' -x .env "$LAB/app" "$SOL/app" 2>&1 | tee -a "$SUMMARY"
diff -rq "$LAB/release" "$SOL/release" 2>&1 | tee -a "$SUMMARY"

# Optional: the migration forwards and backwards, the same gate for a CI service, the go-live review from a clean checkout (the page is started again)
say "== optional: verify a database migration forwards and backwards"
start_bg c05 m15-app
wait_for http://127.0.0.1:8600/health 90 || { say "FAIL m15-cloud: the page did not start again"; exit 1; }
B o1 0 'PASS release-migration' <<'EOF'
uv run python -m app.release migrate check
EOF
B o2 0 'removed: the four release tables' <<'EOF'
uv run python -m app.release migrate down
EOF
B o3 0 'evidence panel shown, assist not shown' <<'EOF'
uv run python -m app.release peek TKT-48213 --as tomas
EOF
B o4 0 'migrated: app.release_state' <<'EOF'
uv run python -m app.release migrate up
EOF
say "== optional: show the same gate to a CI service"
B o5 0 'name: release-gate' <<'EOF'
cat release/ci.yml
EOF
B o6 0 'PASS release-gate' <<'EOF'
sh release/ci.sh
EOF
say "== optional: checkpoint, a go-live review from a clean checkout"
B o7 0 'fingerprint [0-9a-f]{64}' <<'EOF'
uv run python -m app.release fingerprint
EOF
B o8 0 'PASS release-golive' <<'EOF'
sh release/ci.sh --clean
EOF

# ---- 3. teardown --------------------------------------------------------------------------------------------------
say "== 3. teardown"
stop_bg c05
stop_bg c04
B c26 0 'Removed|Stopped' <<'EOF'
docker compose down
EOF
( cd "$LAB" && "${SCRUB[@]}" make restore-m15 ) > "$OUT/restore.out" 2>&1
say "restore-m15: $(tail -1 "$OUT/restore.out")"
for p in 5460 8600 8610 8613; do nc -z 127.0.0.1 "$p" 2>/dev/null && { say "FAIL m15-cloud: port $p is still busy"; FAILED=1; }; done

# ---- 4. the machine checks ----------------------------------------------------------------------------------------
say "== 4. checks.json and optional.checks.json (each run from the repository root)"
python3 - "$ROOT" "$OUT" "$LABS/m15/checks.json" "$LABS/m15/optional.checks.json" >> "$SUMMARY" <<'PY'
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

if [ "$FAILED" = 0 ]; then say "PASS m15-cloud: every block ended as expected and every check passed"; exit 0; fi
say "FAIL m15-cloud: see the lines above marked UNEXPECTED, FAIL or lacks"
exit 1
