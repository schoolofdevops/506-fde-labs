#!/usr/bin/env bash
# Module 22 end-to-end run on a fresh Linux VM, with no interaction and no secrets.
#
# What it does, in order (all from the module 22 starting files):
#   1. starter checks         run_check.sh start core   (the documented failures are expected)
#   2. the learner path       every command of the lab page in order, under its block id (c01..c20, e1, e2, o1..o3, e3),
#                             applying the reference solution one edit at a time where the page asks for an edit
#   3. teardown               stops the services it started, docker compose down, make restore-m22
#   4. the machine checks     every entry of labs/m22/checks.json and labs/m22/optional.checks.json
#
# Needs: bash, python3, git, curl, jq, docker with the compose plugin (the daemon running), uv, make, nc.
# Needs ports 5460, 8600, 8610, 8611 and 8613 free. Starts the lab database with docker compose (project in labs/fde-lab).
# Sends no secrets: every command runs as  env -i HOME PATH TERM=dumb LANG=C.UTF-8  (plus DOCKER_HOST, XDG_RUNTIME_DIR,
# DOCKER_CONFIG and DOCKER_CONTEXT only when they are already set, by name, so docker can find its daemon).
# Run it after the module 19, 20 and 21 runs on the same VM (their solution trees restored first): module 22 starts from the module 21 solution tree.
#
# Usage (from any folder, with a copy of the repository's labs/ tree next to it):
#     labs/m22/tools/cloud_run.sh [OUTPUT_DIR]          default OUTPUT_DIR: ./m22-cloud-out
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
SOL="$LABS/m22/solution"
OUT="$(mkdir -p "${1:-./m22-cloud-out}" && cd "${1:-./m22-cloud-out}" && pwd)"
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
  command -v "$t" >/dev/null 2>&1 || { say "SKIP m22-cloud: $t is not installed"; exit 2; }
done
"${SCRUB[@]}" docker compose version >/dev/null 2>&1 || { say "SKIP m22-cloud: docker compose is not available"; exit 2; }
"${SCRUB[@]}" docker info >/dev/null 2>&1 || { say "SKIP m22-cloud: the docker daemon is not running"; exit 2; }
for p in 5460 8600 8610 8611 8613; do
  nc -z 127.0.0.1 "$p" 2>/dev/null && { say "SKIP m22-cloud: port $p is already in use"; exit 2; }
done
[ -d "$LAB/app" ] && [ -d "$SOL/app" ] || { say "SKIP m22-cloud: run this from a copy of the repository that has labs/fde-lab and labs/m22"; exit 2; }
say "m22 cloud run, $(date -u +%Y-%m-%dT%H:%M:%SZ), $(uname -sm), docker $("${SCRUB[@]}" docker version --format '{{.Server.Version}}' 2>/dev/null), uv $(uv --version | cut -d' ' -f2), python $("${SCRUB[@]}" bash -c "cd '$LAB' && uv run python --version" 2>/dev/null | cut -d' ' -f2)"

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
  stop_bg c05
  stop_bg c04
  ( cd "$LAB" && "${SCRUB[@]}" docker compose down ) >/dev/null 2>&1
}
trap cleanup EXIT

# ---- 1. the starter checks ---------------------------------------------------------------------------------------
say "== 1. starter checks (failures are expected here)"
( cd "$ROOT" && "$LABS/m22/run_check.sh" start core ) > "$OUT/start-core.out" 2>&1
rc=$?; echo "$rc" > "$OUT/start-core.exit"; echo "labs/m22/run_check.sh start core" > "$OUT/start-core.cmd"
want="FAIL m22-reuse: not yet right: tests, contract, run"
if [ "$rc" = 1 ] && grep -qF -- "$want" "$OUT/start-core.out"; then say "starter core: exit 1, as documented ($want)"
else say "starter core: UNEXPECTED exit $rc"; tail -3 "$OUT/start-core.out" | tee -a "$SUMMARY"; FAILED=1; fi

# ---- 2. the learner path -----------------------------------------------------------------------------------------
say "== 2. the learner path, from the starting files"
B c01 0 'PASS restore-m22' <<'EOF'
make restore-m22
EOF
B c02 0 'migrated: app.practice_cases' <<'EOF'
make m22-migrate
EOF
B c03 0 'What in the Corvane connector is worth building once' <<'EOF'
uv run fde message support field-feedback
EOF
start_bg c04 m22-mocks
wait_for http://127.0.0.1:8610/health 90 && wait_for http://127.0.0.1:8611/health 90 && wait_for http://127.0.0.1:8613/health 90 \
  || { say "FAIL m22-cloud: the mocks did not start"; tail -5 "$OUT/c04.out" | tee -a "$SUMMARY"; exit 1; }
start_bg c05 m22-app
wait_for http://127.0.0.1:8600/health 90 || { say "FAIL m22-cloud: the page did not start"; tail -5 "$OUT/c05.out" | tee -a "$SUMMARY"; exit 1; }
B c06 0 'numbers add up: yes' <<'EOF'
uv run python -m app.connector sync --full
EOF
B c07 0 '560 cases in weeks 1 to 8' <<'EOF'
uv run python -m app.metrics load
EOF

# Part A: the second source
B c08 0 'EVT-00001' <<'EOF'
curl -s 'http://127.0.0.1:8611/events?limit=2' | jq
EOF

# Part B: a profile for each source
B c09 0 'created deliverables/support/profiles/carrier.toml' <<'EOF'
uv run python -m app.reuse init
EOF
B c10 1 'FAIL reuse-profile: carrier has 16 blank settings' <<'EOF'
uv run python -m app.reuse profile carrier
EOF
E e1 "deliverables/support/profiles/carrier.toml replaced by labs/m22/solution/deliverables/support/profiles/carrier.toml (the 16 blanks filled in)"
cp "$SOL/deliverables/support/profiles/carrier.toml" "$LAB/deliverables/support/profiles/carrier.toml"
B c11 0 'PASS reuse-profile: carrier: 26 settings' <<'EOF'
uv run python -m app.reuse profile carrier
EOF
if diff -q "$LAB/deliverables/support/profiles/corvane.toml" "$SOL/deliverables/support/profiles/corvane.toml" >/dev/null; then say "corvane.toml equals the reference"
else say "corvane.toml DIFFERS from the reference"; diff "$LAB/deliverables/support/profiles/corvane.toml" "$SOL/deliverables/support/profiles/corvane.toml" | tee -a "$SUMMARY"; FAILED=1; fi

# Part C: the same contract tests for both sources
B c12 1 '4 failed, 8 passed' <<'EOF'
uv run pytest app/tests/test_connector_contract.py -vv --tb=no -rN
EOF

# Part D: the mapping, test first
B c13 1 '6 failed, 6 passed' <<'EOF'
uv run pytest app/tests/test_reuse_mapping.py --tb=no
EOF
E e2 "app/reuse/mapping.py replaced by labs/m22/solution/app/reuse/mapping.py (the function body)"
cp "$SOL/app/reuse/mapping.py" "$LAB/app/reuse/mapping.py"
sleep 3   # the page reloads when a file under app/ changes
B c14 0 '12 passed' <<'EOF'
uv run pytest app/tests/test_reuse_mapping.py --tb=no
EOF
B c15 0 '12 passed' <<'EOF'
uv run pytest app/tests/test_connector_contract.py -vv --tb=no -rN
EOF

# Part E: one reader, two sources
B c16 0 'numbers add up: yes' <<'EOF'
uv run python -m app.reuse run carrier
EOF
B c17 0 'numbers add up: yes' <<'EOF'
uv run python -m app.reuse run corvane
EOF
B c18 0 '26 profile settings \(17 differ\)' <<'EOF'
uv run python -m app.reuse inventory
EOF

# Part F: the evidence and the check
B c19 0 "Three engagements' worth is not available" <<'EOF'
uv run python -m app.reuse evidence
EOF
say "core path: the files now equal the reference (the check below needs port 8600, so the page is stopped first):"
stop_bg c05
B c20 0 'PASS m22-reuse' <<'EOF'
make m22-check
EOF
# the check must leave your data as it found it: the funnel agrees again (the release log, the spans and the stored sessions)
B c20r 0 '12 of 21 in the stored sessions: they agree' <<'EOF'
uv run python -m app.metrics funnel
EOF
diff -rq -x __pycache__ -x .pytest_cache -x '*.pyc' -x .env "$LAB/app" "$SOL/app" 2>&1 | tee -a "$SUMMARY"

# Optional: the product memo and the checkpoint (no page needed)
say "== optional: the product memo and the checkpoint"
B o1 0 'created deliverables/support/product-proposal.md' <<'EOF'
uv run fde doc new product-proposal support
EOF
E e3 "the memo written: labs/m22/solution/deliverables/support/product-proposal.md copied to labs/fde-lab/deliverables/support/"
cp "$SOL/deliverables/support/product-proposal.md" "$LAB/deliverables/support/product-proposal.md"
B o2 0 'PASS doc-product-proposal' <<'EOF'
uv run fde doc check product-proposal support
EOF
B o3 0 'PASS reuse-checkpoint' <<'EOF'
uv run python -m app.reuse checkpoint
EOF

# ---- 3. teardown (not on the page: the proof run leaves nothing behind) --------------------------------------------
say "== 3. teardown"
stop_bg c04
( cd "$LAB" && "${SCRUB[@]}" docker compose down ) > "$OUT/teardown.out" 2>&1
say "docker compose down: exit $?"
( cd "$LAB" && "${SCRUB[@]}" make restore-m22 ) > "$OUT/restore.out" 2>&1
say "restore-m22: $(tail -1 "$OUT/restore.out")"
for p in 5460 8600 8610 8611 8613; do nc -z 127.0.0.1 "$p" 2>/dev/null && { say "FAIL m22-cloud: port $p is still busy"; FAILED=1; }; done

# ---- 4. the machine checks ----------------------------------------------------------------------------------------
say "== 4. checks.json and optional.checks.json (each run from the repository root)"
python3 - "$ROOT" "$OUT" "$LABS/m22/checks.json" "$LABS/m22/optional.checks.json" >> "$SUMMARY" <<'PY'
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

if [ "$FAILED" = 0 ]; then say "PASS m22-cloud: every block ended as expected and every check passed"; exit 0; fi
say "FAIL m22-cloud: see the lines above marked UNEXPECTED, FAIL or lacks"
exit 1
