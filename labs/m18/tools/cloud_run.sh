#!/usr/bin/env bash
# Module 18 end-to-end run on a fresh Linux VM, with no interaction and no secrets.
#
# What it does, in order (all from the module 18 starting files):
#   1. starter checks         run_check.sh start core   (the documented failures are expected)
#   2. the learner path       every command of the lab page in order, under its block id (c01..c24, e1, e2, e3, e4, o1..o4, d1..d13),
#                             applying the reference solution one edit at a time where the page asks for an edit
#   3. teardown               stops the services it started, docker compose down, make restore-m18
#   4. the machine checks     every entry of labs/m18/checks.json and labs/m18/optional.checks.json
#
# Needs: bash, python3, git, curl, jq, docker with the compose plugin (the daemon running), uv, make, nc.
# Needs ports 5460, 8600, 8610 and 8613 free. Starts the lab database with docker compose (project in labs/fde-lab).
# Sends no secrets: every command runs as  env -i HOME PATH TERM=dumb LANG=C.UTF-8  (plus DOCKER_HOST, XDG_RUNTIME_DIR,
# DOCKER_CONFIG and DOCKER_CONTEXT only when they are already set, by name, so docker can find its daemon).
#
# Usage (from any folder, with a copy of the repository's labs/ tree next to it):
#     labs/m18/tools/cloud_run.sh [OUTPUT_DIR]          default OUTPUT_DIR: ./m18-cloud-out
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
SOL="$LABS/m18/solution"
OUT="$(mkdir -p "${1:-./m18-cloud-out}" && cd "${1:-./m18-cloud-out}" && pwd)"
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
  command -v "$t" >/dev/null 2>&1 || { say "SKIP m18-cloud: $t is not installed"; exit 2; }
done
"${SCRUB[@]}" docker compose version >/dev/null 2>&1 || { say "SKIP m18-cloud: docker compose is not available"; exit 2; }
"${SCRUB[@]}" docker info >/dev/null 2>&1 || { say "SKIP m18-cloud: the docker daemon is not running"; exit 2; }
for p in 5460 8600 8610 8613; do
  nc -z 127.0.0.1 "$p" 2>/dev/null && { say "SKIP m18-cloud: port $p is already in use"; exit 2; }
done
[ -d "$LAB/app" ] && [ -d "$SOL/app" ] || { say "SKIP m18-cloud: run this from a copy of the repository that has labs/fde-lab and labs/m18"; exit 2; }
say "m18 cloud run, $(date -u +%Y-%m-%dT%H:%M:%SZ), $(uname -sm), docker $("${SCRUB[@]}" docker version --format '{{.Server.Version}}' 2>/dev/null), uv $(uv --version | cut -d' ' -f2), python $("${SCRUB[@]}" bash -c "cd '$LAB' && uv run python --version" 2>/dev/null | cut -d' ' -f2)"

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

start_bg() {  # start_bg <id> <make target> [NAME=value ...]  : runs in its own process group, output to <id>.out
  local id="$1" target="$2"; shift 2
  local extra=("$@")
  printf '%smake %s\n' "${extra[*]+${extra[*]} }" "$target" > "$OUT/$id.cmd"
  if command -v setsid >/dev/null 2>&1; then
    ( cd "$LAB" && exec setsid "${SCRUB[@]}" ${extra[@]+"${extra[@]}"} make "$target" ) > "$OUT/$id.out" 2>&1 &
  else
    ( cd "$LAB" && exec "${SCRUB[@]}" ${extra[@]+"${extra[@]}"} make "$target" ) > "$OUT/$id.out" 2>&1 &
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
  stop_bg d1
  stop_bg c15
  stop_bg c05
  stop_bg c04
  ( cd "$LAB" && "${SCRUB[@]}" docker compose down ) >/dev/null 2>&1
}
trap cleanup EXIT

# ---- 1. the starter checks ---------------------------------------------------------------------------------------
say "== 1. starter checks (failures are expected here)"
( cd "$ROOT" && "$LABS/m18/run_check.sh" start core ) > "$OUT/start-core.out" 2>&1
rc=$?; echo "$rc" > "$OUT/start-core.exit"; echo "labs/m18/run_check.sh start core" > "$OUT/start-core.cmd"
want="FAIL m18-adoption: not yet right: tests, patterns, replay, plan"
if [ "$rc" = 1 ] && grep -qF -- "$want" "$OUT/start-core.out"; then say "starter core: exit 1, as documented ($want)"
else say "starter core: UNEXPECTED exit $rc"; tail -3 "$OUT/start-core.out" | tee -a "$SUMMARY"; FAILED=1; fi

# ---- 2. the learner path -----------------------------------------------------------------------------------------
say "== 2. the learner path, from the starting files"
B c01 0 'PASS restore-m18' <<'EOF'
make restore-m18
EOF
B c02 0 'cleared: var/traces.jsonl' <<'EOF'
make m18-migrate
EOF
B c03 0 'Third, a narrower rollout' <<'EOF'
uv run fde message support adoption
EOF
start_bg c04 m18-mocks
wait_for http://127.0.0.1:8610/health 90 && wait_for http://127.0.0.1:8613/health 90 || { say "FAIL m18-cloud: the mocks did not start"; tail -5 "$OUT/c04.out" | tee -a "$SUMMARY"; exit 1; }
start_bg c05 m18-app
wait_for http://127.0.0.1:8600/health 90 || { say "FAIL m18-cloud: the page did not start"; tail -5 "$OUT/c05.out" | tee -a "$SUMMARY"; exit 1; }
B c06 0 'numbers add up: yes' <<'EOF'
uv run python -m app.connector sync --full
EOF

# Part A: what the observer saw, and what the application recorded
B c07 0 'agree on every ticket: yes' <<'EOF'
uv run python -m app.adoption load
EOF
B c08 0 'your rule says' <<'EOF'
uv run python -m app.adoption session meera TKT-48213
EOF
B c09 0 'your rule says' <<'EOF'
uv run python -m app.adoption session tomas TKT-44047
EOF
B c10 0 'What the sessions show' <<'EOF'
uv run python -m app.adoption report
EOF

# Part B: the rule that sorts a session, test first
B c11 1 '7 failed, 3 passed' <<'EOF'
uv run pytest app/tests/test_adoption_rules.py --tb=no
EOF
E e1 "app/adoption/rules.py replaced by labs/m18/solution/app/adoption/rules.py (the function body)"
cp "$SOL/app/adoption/rules.py" "$LAB/app/adoption/rules.py"
sleep 3   # the page reloads when a file under app/ changes
B c12 0 '10 passed' <<'EOF'
uv run pytest app/tests/test_adoption_rules.py --tb=no
EOF
B c13 0 'view before typing' <<'EOF'
uv run python -m app.adoption report
EOF

# Part C: one change, tested
B c14 0 'assist in view before typing' <<'EOF'
uv run python -m app.adoption replay --placement before_note
EOF
stop_bg c05
start_bg c15 m18-app ASSIST_PLACEMENT=before_note
wait_for http://127.0.0.1:8600/health 90 || { say "FAIL m18-cloud: the page did not start again with the setting"; tail -5 "$OUT/c15.out" | tee -a "$SUMMARY"; exit 1; }
B c16 0 'block 3 of 4, before the note box' <<'EOF'
uv run python -m app.adoption layout
EOF

# Part D: a narrower rollout, and the plan
B c17 0 'stage is now opt_in' <<'EOF'
uv run python -m app.release stage opt_in
EOF
B c18 0 'added meera' <<'EOF'
uv run python -m app.release cohort add meera
EOF
B c19 0 'added joel' <<'EOF'
uv run python -m app.release cohort add joel
EOF
B c20 0 'sees the assist' <<'EOF'
uv run python -m app.adoption who
EOF
B c21 0 'created deliverables/support' <<'EOF'
uv run fde doc new rollout-plan support
EOF
E e2 "the rollout plan written: labs/m18/solution/deliverables/support/rollout-plan.md copied to labs/fde-lab/deliverables/support/"
cp "$LABS/m18/solution/deliverables/support/rollout-plan.md" "$LAB/deliverables/support/rollout-plan.md"
B c22 0 'PASS doc-rollout-plan' <<'EOF'
uv run fde doc check rollout-plan support
EOF
say "core path: the files now equal the reference (the check below needs port 8600, so the page is stopped first):"
stop_bg c15
B c23 0 'PASS m18-adoption' <<'EOF'
make m18-check
EOF
diff -rq -x __pycache__ -x .pytest_cache -x '*.pyc' -x .env "$LAB/app" "$SOL/app" 2>&1 | tee -a "$SUMMARY"

# Optional: the reply to the executive escalation
say "== optional: the reply to the executive escalation"
B o1 0 'Why are we paying for this' <<'EOF'
uv run fde message support escalation
EOF
B o2 0 'created deliverables/support' <<'EOF'
uv run fde doc new escalation-reply support
EOF
B o3 1 'FAIL doc-escalation-reply' <<'EOF'
uv run fde doc check escalation-reply support
EOF
E e3 "the reply written: labs/m18/solution/deliverables/support/escalation-reply.md copied to labs/fde-lab/deliverables/support/"
cp "$LABS/m18/solution/deliverables/support/escalation-reply.md" "$LAB/deliverables/support/escalation-reply.md"
B o4 0 'PASS doc-escalation-reply' <<'EOF'
uv run fde doc check escalation-reply support
EOF

# Optional: the checkpoint, the incident drill (the page is started again with the stale-copy limit too high to refuse, and no staged release)
say "== optional: the incident drill"
start_bg d1 m18-app RELEASE_CONTROL=off STALE_COPY_LIMIT_MINUTES=100000
wait_for http://127.0.0.1:8600/health 90 || { say "FAIL m18-cloud: the page did not start for the drill"; tail -5 "$OUT/d1.out" | tee -a "$SUMMARY"; exit 1; }
B d2 0 'page showed' <<'EOF'
uv run python -m app.incident inject
EOF
B d3 0 'answered 429' <<'EOF'
uv run python -m app.incident timeline
EOF
B d4 0 'affected' <<'EOF'
uv run python -m app.incident affected
EOF
B d5 0 'GENERATION_ENABLED is now off' <<'EOF'
uv run python -m app.ai switch GENERATION_ENABLED off
EOF
B d6 0 'recovered +yes' <<'EOF'
uv run python -m app.incident recover
EOF
B d7 0 'GENERATION_ENABLED is now on' <<'EOF'
uv run python -m app.ai switch GENERATION_ENABLED on
EOF
for k in incident-initial incident-recovery pir; do
  case "$k" in incident-initial) n=d8;; incident-recovery) n=d9;; *) n=d10;; esac
  B "$n" 0 'created deliverables/support' <<EOF
uv run fde doc new $k support
EOF
done
E e4 "the three incident documents written: labs/m18/solution/deliverables/support/{incident-initial,incident-recovery,pir}.md copied to labs/fde-lab/deliverables/support/"
for k in incident-initial incident-recovery pir; do cp "$LABS/m18/solution/deliverables/support/$k.md" "$LAB/deliverables/support/$k.md"; done
B d11 0 'PASS doc-incident-initial' <<'EOF'
uv run fde doc check incident-initial support
EOF
B d12 0 'PASS doc-incident-recovery' <<'EOF'
uv run fde doc check incident-recovery support
EOF
B d13 0 'PASS doc-pir' <<'EOF'
uv run fde doc check pir support
EOF

# ---- 3. teardown -------------------------------------------------------------------------------------------------
say "== 3. teardown"
stop_bg d1
stop_bg c04
B c24 0 'Removed|Stopped' <<'EOF'
docker compose down
EOF
( cd "$LAB" && "${SCRUB[@]}" make restore-m18 ) > "$OUT/restore.out" 2>&1
say "restore-m18: $(tail -1 "$OUT/restore.out")"
for p in 5460 8600 8610 8613; do nc -z 127.0.0.1 "$p" 2>/dev/null && { say "FAIL m18-cloud: port $p is still busy"; FAILED=1; }; done

# ---- 4. the machine checks ----------------------------------------------------------------------------------------
say "== 4. checks.json and optional.checks.json (each run from the repository root)"
python3 - "$ROOT" "$OUT" "$LABS/m18/checks.json" "$LABS/m18/optional.checks.json" >> "$SUMMARY" <<'PY'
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

if [ "$FAILED" = 0 ]; then say "PASS m18-cloud: every block ended as expected and every check passed"; exit 0; fi
say "FAIL m18-cloud: see the lines above marked UNEXPECTED, FAIL or lacks"
exit 1
