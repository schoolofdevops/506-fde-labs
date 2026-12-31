#!/usr/bin/env bash
# Module 13 end-to-end run on a fresh Linux VM, with no interaction and no secrets.
#
# What it does, in order (all from the module 13 starting files):
#   1. starter checks         run_check.sh start core|questionnaire|comparison   (the documented failures are expected)
#   2. the learner path       every command of the lab page in order, under its block id (c01..c23, o1..o7),
#                             applying the reference solution one edit at a time where the page asks for an edit
#   3. teardown               stops the services it started, docker compose down, make restore-m13
#   4. the machine checks     every entry of labs/m13/checks.json and labs/m13/optional.checks.json
#
# Needs: bash, python3, git, curl, jq, docker with the compose plugin (the daemon running), uv, make, nc.
# Needs ports 5460, 8600, 8610 and 8613 free. Starts the lab database with docker compose (project in labs/fde-lab).
# Sends no secrets: every command runs as  env -i HOME PATH TERM=dumb LANG=C.UTF-8  (plus DOCKER_HOST, XDG_RUNTIME_DIR,
# DOCKER_CONFIG and DOCKER_CONTEXT only when they are already set, by name, so docker can find its daemon).
#
# Usage (from any folder, with a copy of the repository's labs/ tree next to it):
#     labs/m13/tools/cloud_run.sh [OUTPUT_DIR]          default OUTPUT_DIR: ./m13-cloud-out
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
SOL="$LABS/m13/solution"
OUT="$(mkdir -p "${1:-./m13-cloud-out}" && cd "${1:-./m13-cloud-out}" && pwd)"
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
  command -v "$t" >/dev/null 2>&1 || { say "SKIP m13-cloud: $t is not installed"; exit 2; }
done
"${SCRUB[@]}" docker compose version >/dev/null 2>&1 || { say "SKIP m13-cloud: docker compose is not available"; exit 2; }
"${SCRUB[@]}" docker info >/dev/null 2>&1 || { say "SKIP m13-cloud: the docker daemon is not running"; exit 2; }
for p in 5460 8600 8610 8613; do
  nc -z 127.0.0.1 "$p" 2>/dev/null && { say "SKIP m13-cloud: port $p is already in use"; exit 2; }
done
[ -d "$LAB/app" ] && [ -d "$SOL/app" ] || { say "SKIP m13-cloud: run this from a copy of the repository that has labs/fde-lab and labs/m13"; exit 2; }
say "m13 cloud run, $(date -u +%Y-%m-%dT%H:%M:%SZ), $(uname -sm), docker $("${SCRUB[@]}" docker version --format '{{.Server.Version}}' 2>/dev/null), uv $(uv --version | cut -d' ' -f2), python $("${SCRUB[@]}" bash -c "cd '$LAB' && uv run python --version" 2>/dev/null | cut -d' ' -f2)"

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
for which in core questionnaire comparison; do
  ( cd "$ROOT" && "$LABS/m13/run_check.sh" start "$which" ) > "$OUT/start-$which.out" 2>&1
  rc=$?; echo "$rc" > "$OUT/start-$which.exit"; echo "labs/m13/run_check.sh start $which" > "$OUT/start-$which.cmd"
  case "$which" in core) want="FAIL m13-architecture: not yet right: tests, guard, fallback, decision";;
                   questionnaire) want="FAIL m13-questionnaire";; comparison) want="FAIL m13-comparison";; esac
  if [ "$rc" = 1 ] && grep -qF -- "$want" "$OUT/start-$which.out"; then say "starter $which: exit 1, as documented ($want)"
  else say "starter $which: UNEXPECTED exit $rc"; tail -3 "$OUT/start-$which.out" | tee -a "$SUMMARY"; FAILED=1; fi
done

# ---- 2. the learner path -----------------------------------------------------------------------------------------
say "== 2. the learner path, from the starting files"
rm -f "$LAB/deliverables/support/adr.md" "$LAB/deliverables/support/review-answers.md" "$LAB/deliverables/support/deployment-comparison.md"
N() { grep -Eo '[0-9]+ completion request' "$OUT/$1.out" | grep -Eo '^[0-9]+'; }   # the count a `review calls` block printed
B c01 0 'PASS restore-m13' <<'EOF'
make restore-m13
EOF
B c02 0 'migrated: app.settings' <<'EOF'
make m13-migrate
EOF
B c03 0 'one-page decision' <<'EOF'
uv run fde message support late-restriction
EOF
start_bg c04 m13-mocks
wait_for http://127.0.0.1:8610/health 90 && wait_for http://127.0.0.1:8613/health 90 || { say "FAIL m13-cloud: the mocks did not start"; tail -5 "$OUT/c04.out" | tee -a "$SUMMARY"; exit 1; }
start_bg c05 m13-app
wait_for http://127.0.0.1:8600/ 90 || { say "FAIL m13-cloud: the page did not start"; tail -5 "$OUT/c05.out" | tee -a "$SUMMARY"; exit 1; }
B c06 0 'numbers add up: yes' <<'EOF'
uv run python -m app.connector sync --full
EOF

# Part A: switch it off, and find what still talks
B c07 0 'EXTERNAL_MODEL_CALLS is now off' <<'EOF'
uv run python -m app.ai switch EXTERNAL_MODEL_CALLS off
EOF
B c08 0 'switched off' <<'EOF'
curl -s http://127.0.0.1:8600/tickets/TKT-48213 | grep -E '<h2>|switched off'
EOF
B c09 0 'model endpoint: 0 completion request' <<'EOF'
uv run python -m app.review calls
EOF
B c10 0 'model chooses' <<'EOF'
uv run python -m app.actions compare TKT-48213
EOF
B c11 0 'model endpoint: [1-9][0-9]* completion request' <<'EOF'
uv run python -m app.review calls
EOF
LEAK="$(N c11)"; say "leak: $LEAK request(s) reached the model endpoint with the switch off (the reference decision record says 3)"
[ "$LEAK" = 3 ] || say "NOTE: update 'sent 3 requests' in labs/m13/solution/work/adr.md and the lab page to $LEAK"
B c12 1 '8 failed' <<'EOF'
uv run pytest app/tests/test_egress.py --tb=no
EOF
E e1 "app/ai/egress.py replaced by labs/m13/solution/app/ai/egress.py (the body of decide)"
cp "$SOL/app/ai/egress.py" "$LAB/app/ai/egress.py"
B c13 0 '8 passed' <<'EOF'
uv run pytest app/tests/test_egress.py --tb=no
EOF
B c14 1 '5 failed, 1 passed' <<'EOF'
uv run pytest app/tests/test_model_guard.py --tb=no
EOF
E e2 "app/ai/adapter.py replaced by labs/m13/solution/app/ai/adapter.py (the guard in complete)"
cp "$SOL/app/ai/adapter.py" "$LAB/app/ai/adapter.py"
sleep 3   # the page reloads when a file under app/ changes
B c15 0 '6 passed' <<'EOF'
uv run pytest app/tests/test_model_guard.py --tb=no
EOF
B c16 0 'not asked: blocked: EXTERNAL_MODEL_CALLS is off' <<'EOF'
uv run python -m app.actions compare TKT-48213
EOF
B c17 0 'model endpoint: [1-9][0-9]* completion request' <<'EOF'
uv run python -m app.review calls
EOF
[ "$(N c17)" = "$LEAK" ] || { say "block c17: the count moved after the fix ($LEAK -> $(N c17))"; FAILED=1; }

# Part B: the decision record
B c18 0 'Support access' <<'EOF'
uv run python -m app.review facts
EOF
B c19 0 'created deliverables/support/adr.md' <<'EOF'
uv run fde doc new adr support
EOF
E e3 "deliverables/support/adr.md replaced by labs/m13/solution/work/adr.md, with the request count of block c11 written in"
sed "s/sent 3 requests/sent ${LEAK:-3} requests/" "$SOL/work/adr.md" > "$LAB/deliverables/support/adr.md"
B c20 0 'PASS doc-adr' <<'EOF'
uv run fde doc check adr support
EOF
B c21 0 '20 passed' <<'EOF'
make m13-test
EOF
B c22 0 'PASS m13-architecture' <<'EOF'
make m13-check
EOF
say "core path: the app now equals the reference:"
diff -rq -x __pycache__ -x .pytest_cache -x '*.pyc' -x .env "$LAB/app" "$SOL/app" 2>&1 | tee -a "$SUMMARY"

# Optional: the questionnaire (the check turned the switch back on)
say "== optional: answer the architecture review questionnaire"
B o1 2 'is not on the list of hosts' <<'EOF'
MODEL_ALLOWED_HOSTS=models.example uv run python -m app.ai ask classify_ticket TKT-48213
EOF
B o2 0 'created deliverables/support/review-answers.md' <<'EOF'
uv run fde doc new review-answers support
EOF
E e4 "deliverables/support/review-answers.md replaced by labs/m13/solution/work/review-answers.md"
cp "$SOL/work/review-answers.md" "$LAB/deliverables/support/review-answers.md"
B o3 0 'PASS doc-review-answers' <<'EOF'
uv run fde doc check review-answers support
EOF
B o4 0 'PASS m13-questionnaire' <<'EOF'
uv run python scripts/check_m13.py questionnaire
EOF

# Optional: the comparison of the three deployment models
say "== optional: compare the three deployment models"
B o5 0 'created deliverables/support/deployment-comparison.md' <<'EOF'
uv run fde doc new deployment-comparison support
EOF
E e5 "deliverables/support/deployment-comparison.md replaced by labs/m13/solution/work/deployment-comparison.md"
cp "$SOL/work/deployment-comparison.md" "$LAB/deliverables/support/deployment-comparison.md"
B o6 0 'PASS doc-deployment-comparison' <<'EOF'
uv run fde doc check deployment-comparison support
EOF
B o7 0 'PASS m13-comparison' <<'EOF'
uv run python scripts/check_m13.py comparison
EOF

# ---- 3. teardown --------------------------------------------------------------------------------------------------
say "== 3. teardown"
stop_bg c05
stop_bg c04
B c23 0 'Removed|Stopped' <<'EOF'
docker compose down
EOF
( cd "$LAB" && "${SCRUB[@]}" make restore-m13 ) > "$OUT/restore.out" 2>&1
say "restore-m13: $(tail -1 "$OUT/restore.out")"
rm -f "$LAB/deliverables/support/adr.md" "$LAB/deliverables/support/review-answers.md" "$LAB/deliverables/support/deployment-comparison.md"
for p in 5460 8600 8610 8613; do nc -z 127.0.0.1 "$p" 2>/dev/null && { say "FAIL m13-cloud: port $p is still busy"; FAILED=1; }; done

# ---- 4. the machine checks ----------------------------------------------------------------------------------------
say "== 4. checks.json and optional.checks.json (each run from the repository root)"
python3 - "$ROOT" "$OUT" "$LABS/m13/checks.json" "$LABS/m13/optional.checks.json" >> "$SUMMARY" <<'PY'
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

if [ "$FAILED" = 0 ]; then say "PASS m13-cloud: every block ended as expected and every check passed"; exit 0; fi
say "FAIL m13-cloud: see the lines above marked UNEXPECTED, FAIL or lacks"
exit 1
