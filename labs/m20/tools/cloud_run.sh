#!/usr/bin/env bash
# Module 20 end-to-end run on a fresh Linux VM, with no interaction and no secrets.
#
# What it does, in order (all from the module 20 starting files):
#   1. starter checks         run_check.sh start core   (the documented failures are expected)
#   2. the learner path       every command of the lab page in order, under its block id (c01..c16, e1..e4, o1..o4, e5, e6),
#                             applying the reference solution one edit at a time where the page asks for an edit
#   3. teardown               stops the services it started, docker compose down, make restore-m20
#   4. the machine checks     every entry of labs/m20/checks.json and labs/m20/optional.checks.json
#
# Needs: bash, python3, git, curl, jq, docker with the compose plugin (the daemon running), uv, make, nc.
# Needs ports 5460, 8600, 8610 and 8613 free. Starts the lab database with docker compose (project in labs/fde-lab).
# Sends no secrets: every command runs as  env -i HOME PATH TERM=dumb LANG=C.UTF-8  (plus DOCKER_HOST, XDG_RUNTIME_DIR,
# DOCKER_CONFIG and DOCKER_CONTEXT only when they are already set, by name, so docker can find its daemon).
# Run it after the module 19 run on the same VM: module 20 starts from the module 19 solution tree.
#
# Usage (from any folder, with a copy of the repository's labs/ tree next to it):
#     labs/m20/tools/cloud_run.sh [OUTPUT_DIR]          default OUTPUT_DIR: ./m20-cloud-out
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
SOL="$LABS/m20/solution"
OUT="$(mkdir -p "${1:-./m20-cloud-out}" && cd "${1:-./m20-cloud-out}" && pwd)"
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
  command -v "$t" >/dev/null 2>&1 || { say "SKIP m20-cloud: $t is not installed"; exit 2; }
done
"${SCRUB[@]}" docker compose version >/dev/null 2>&1 || { say "SKIP m20-cloud: docker compose is not available"; exit 2; }
"${SCRUB[@]}" docker info >/dev/null 2>&1 || { say "SKIP m20-cloud: the docker daemon is not running"; exit 2; }
for p in 5460 8600 8610 8613; do
  nc -z 127.0.0.1 "$p" 2>/dev/null && { say "SKIP m20-cloud: port $p is already in use"; exit 2; }
done
[ -d "$LAB/app" ] && [ -d "$SOL/app" ] || { say "SKIP m20-cloud: run this from a copy of the repository that has labs/fde-lab and labs/m20"; exit 2; }
say "m20 cloud run, $(date -u +%Y-%m-%dT%H:%M:%SZ), $(uname -sm), docker $("${SCRUB[@]}" docker version --format '{{.Server.Version}}' 2>/dev/null), uv $(uv --version | cut -d' ' -f2), python $("${SCRUB[@]}" bash -c "cd '$LAB' && uv run python --version" 2>/dev/null | cut -d' ' -f2)"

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

# set_expected <name=value>...   what the learner does by hand in deliverables/support/assumptions.toml: change a value in the [expected] table
set_expected() {
  python3 - "$LAB/deliverables/support/assumptions.toml" "$@" <<'PY'
import re, sys
path, *pairs = sys.argv[1:]
text = open(path).read()
head, _, rest = text.partition("[expected]\n")
body, sep, tail = rest.partition("\n[high]")
for pair in pairs:
    name, value = pair.split("=")
    body, n = re.subn(rf"^{name} = \S+", f"{name} = {value}", body, flags=re.M)
    assert n == 1, name
open(path, "w").write(head + "[expected]\n" + body + sep + tail)
PY
}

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
  stop_bg c05
  stop_bg c04
  ( cd "$LAB" && "${SCRUB[@]}" docker compose down ) >/dev/null 2>&1
}
trap cleanup EXIT

# ---- 1. the starter checks ---------------------------------------------------------------------------------------
say "== 1. starter checks (failures are expected here)"
( cd "$ROOT" && "$LABS/m20/run_check.sh" start core ) > "$OUT/start-core.out" 2>&1
rc=$?; echo "$rc" > "$OUT/start-core.exit"; echo "labs/m20/run_check.sh start core" > "$OUT/start-core.cmd"
want="FAIL m20-economics: not yet right: tests, model, report"
if [ "$rc" = 1 ] && grep -qF -- "$want" "$OUT/start-core.out"; then say "starter core: exit 1, as documented ($want)"
else say "starter core: UNEXPECTED exit $rc"; tail -3 "$OUT/start-core.out" | tee -a "$SUMMARY"; FAILED=1; fi

# ---- 2. the learner path -----------------------------------------------------------------------------------------
say "== 2. the learner path, from the starting files"
B c01 0 'PASS restore-m20' <<'EOF'
make restore-m20
EOF
B c02 0 'migrated: app.practice_cases' <<'EOF'
make m20-migrate
EOF
B c03 0 'Second, what the hours are worth' <<'EOF'
uv run fde message support business-case
EOF
start_bg c04 m20-mocks
wait_for http://127.0.0.1:8610/health 90 && wait_for http://127.0.0.1:8613/health 90 || { say "FAIL m20-cloud: the mocks did not start"; tail -5 "$OUT/c04.out" | tee -a "$SUMMARY"; exit 1; }
start_bg c05 m20-app
wait_for http://127.0.0.1:8600/health 90 || { say "FAIL m20-cloud: the page did not start"; tail -5 "$OUT/c05.out" | tee -a "$SUMMARY"; exit 1; }
B c06 0 'numbers add up: yes' <<'EOF'
uv run python -m app.connector sync --full
EOF

# Part A: what the application recorded
B c07 0 '560 cases in weeks 1 to 8' <<'EOF'
uv run python -m app.metrics load
EOF

# Part B: the cost of one successful task, test first
B c08 1 '8 failed, 4 passed' <<'EOF'
uv run pytest app/tests/test_economics_rules.py --tb=no
EOF
E e1 "app/economics/rules.py replaced by labs/m20/solution/app/economics/rules.py (the function body)"
cp "$SOL/app/economics/rules.py" "$LAB/app/economics/rules.py"
sleep 3   # the page reloads when a file under app/ changes
B c09 0 '12 passed' <<'EOF'
uv run pytest app/tests/test_economics_rules.py --tb=no
EOF

# Part C: the model, three times
B c10 0 'created deliverables/support/assumptions.toml' <<'EOF'
uv run python -m app.economics init
EOF
B c11 0 'recommendation supported: renew' <<'EOF'
uv run python -m app.economics cost
EOF
E e2 "assumptions file: [expected] adoption = 30"
set_expected adoption=30
B c12 0 '4,925\.00' <<'EOF'
uv run python -m app.economics cost
EOF
E e3 "assumptions file: [expected] acceptance = 60"
set_expected acceptance=60
B c13 0 'recommendation supported: redesign' <<'EOF'
uv run python -m app.economics cost
EOF
if diff -q "$LAB/deliverables/support/assumptions.toml" "$SOL/deliverables/support/assumptions.toml" >/dev/null; then say "assumptions file equals the reference (adoption 30, acceptance 60)"
else say "assumptions file DIFFERS from the reference"; diff "$LAB/deliverables/support/assumptions.toml" "$SOL/deliverables/support/assumptions.toml" | tee -a "$SUMMARY"; FAILED=1; fi

# Part D: the recommendation
B c14 0 'created deliverables/support' <<'EOF'
uv run fde doc new recommendation support
EOF
E e4 "the recommendation written: labs/m20/solution/deliverables/support/recommendation.md copied to labs/fde-lab/deliverables/support/"
cp "$SOL/deliverables/support/recommendation.md" "$LAB/deliverables/support/recommendation.md"
B c15 0 'PASS doc-recommendation' <<'EOF'
uv run fde doc check recommendation support
EOF
say "core path: the files now equal the reference (the check below needs port 8600, so the page is stopped first):"
stop_bg c05
B c16 0 'PASS m20-economics' <<'EOF'
make m20-check
EOF
# the check must leave your data as it found it: the funnel of module 19 agrees again (the release log, the spans and the stored sessions)
B c16r 0 '12 of 21 in the stored sessions: they agree' <<'EOF'
uv run python -m app.metrics funnel
EOF
diff -rq -x __pycache__ -x .pytest_cache -x '*.pyc' -x .env "$LAB/app" "$SOL/app" 2>&1 | tee -a "$SUMMARY"

# Optional: a request for a guaranteed saving (the check loads the observation and the practice weeks again before it exits; these need no page)
say "== optional: the procurement request"
B o1 0 'guaranteed saving' <<'EOF'
uv run fde message support guarantee-request
EOF
B o2 0 'created deliverables/support' <<'EOF'
uv run fde doc new guarantee-reply support
EOF
E e5 "the reply written: labs/m20/solution/deliverables/support/guarantee-reply.md copied to labs/fde-lab/deliverables/support/"
cp "$SOL/deliverables/support/guarantee-reply.md" "$LAB/deliverables/support/guarantee-reply.md"
B o3 0 'PASS doc-guarantee-reply' <<'EOF'
uv run fde doc check guarantee-reply support
EOF

# Optional: rising reopens (the outline's inputs back, then a reopen rate of 10)
say "== optional: rising reopens"
E e6 "assumptions file: [expected] adoption = 60, acceptance = 75, reopen_rate = 10"
set_expected adoption=60 acceptance=75 reopen_rate=10
B o4 0 'recommendation supported: redesign' <<'EOF'
uv run python -m app.economics cost
EOF

# ---- 3. teardown (not on the page: the proof run leaves nothing behind) --------------------------------------------
say "== 3. teardown"
stop_bg c04
( cd "$LAB" && "${SCRUB[@]}" docker compose down ) > "$OUT/teardown.out" 2>&1
say "docker compose down: exit $?"
( cd "$LAB" && "${SCRUB[@]}" make restore-m20 ) > "$OUT/restore.out" 2>&1
say "restore-m20: $(tail -1 "$OUT/restore.out")"
for p in 5460 8600 8610 8613; do nc -z 127.0.0.1 "$p" 2>/dev/null && { say "FAIL m20-cloud: port $p is still busy"; FAILED=1; }; done

# ---- 4. the machine checks ----------------------------------------------------------------------------------------
say "== 4. checks.json and optional.checks.json (each run from the repository root)"
python3 - "$ROOT" "$OUT" "$LABS/m20/checks.json" "$LABS/m20/optional.checks.json" >> "$SUMMARY" <<'PY'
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

if [ "$FAILED" = 0 ]; then say "PASS m20-cloud: every block ended as expected and every check passed"; exit 0; fi
say "FAIL m20-cloud: see the lines above marked UNEXPECTED, FAIL or lacks"
exit 1
