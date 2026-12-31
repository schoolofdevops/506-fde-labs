#!/usr/bin/env bash
# Module 23 end-to-end run on a fresh Linux VM, with no interaction and no secrets.
#
# What it does, in order (all from the module 23 starting files):
#   1. starter checks         run_check.sh start core   (the documented failures are expected)
#   2. the learner path       every command of the lab page in order, under its block id (c01..c23, e1..e4, o1..o6, e5),
#                             applying the reference files one edit at a time where the page asks for an edit
#   3. teardown               stops the ERP it started, make restore-m23
#   4. the machine checks     every entry of labs/m23/checks.json and labs/m23/optional.checks.json
#
# Needs: bash, python3, git, curl, jq, uv, make, nc. Module 23 needs no database and no docker.
# Needs port 8612 free. Sends no secrets: every command runs as  env -i HOME PATH TERM=dumb LANG=C.UTF-8.
# Run it after the module 22 run on the same VM is finished and its services are stopped: module 23 starts from the module 22 solution tree.
#
# Usage (from any folder, with a copy of the repository's labs/ tree next to it):
#     labs/m23/tools/cloud_run.sh [OUTPUT_DIR]          default OUTPUT_DIR: ./m23-cloud-out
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
SOL="$LABS/m23/solution/deliverables/purchasing"
DEL="$LAB/deliverables/purchasing"
OUT="$(mkdir -p "${1:-./m23-cloud-out}" && cd "${1:-./m23-cloud-out}" && pwd)"
SUMMARY="$OUT/summary.txt"
FAILED=0

: > "$SUMMARY"
say() { echo "$*" | tee -a "$SUMMARY"; }

# ---- the scrubbed environment ----------------------------------------------------------------------------------
SCRUB=(env -i HOME="$HOME" PATH="$PATH" TERM=dumb LANG=C.UTF-8)

# ---- preflight ---------------------------------------------------------------------------------------------------
for t in bash python3 git curl jq uv make nc; do
  command -v "$t" >/dev/null 2>&1 || { say "SKIP m23-cloud: $t is not installed"; exit 2; }
done
for p in 8612; do
  nc -z 127.0.0.1 "$p" 2>/dev/null && { say "SKIP m23-cloud: port $p is already in use"; exit 2; }
done
[ -d "$LAB/app" ] && [ -d "$LABS/m23/solution/app" ] || { say "SKIP m23-cloud: run this from a copy of the repository that has labs/fde-lab and labs/m23"; exit 2; }
say "m23 cloud run, $(date -u +%Y-%m-%dT%H:%M:%SZ), $(uname -sm), uv $(uv --version | cut -d' ' -f2), python $("${SCRUB[@]}" bash -c "cd '$LAB' && uv run python --version" 2>/dev/null | cut -d' ' -f2)"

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

cleanup() { stop_bg c03; }
trap cleanup EXIT

# ---- 1. the starter checks ---------------------------------------------------------------------------------------
say "== 1. starter checks (failures are expected here)"
( cd "$ROOT" && "$LABS/m23/run_check.sh" start core ) > "$OUT/start-core.out" 2>&1
rc=$?; echo "$rc" > "$OUT/start-core.exit"; echo "labs/m23/run_check.sh start core" > "$OUT/start-core.cmd"
want="FAIL m23-capstone: not yet right: profile, contract, run, accept, plan"
if [ "$rc" = 1 ] && grep -qF -- "$want" "$OUT/start-core.out"; then say "starter core: exit 1, as documented ($want)"
else say "starter core: UNEXPECTED exit $rc"; tail -3 "$OUT/start-core.out" | tee -a "$SUMMARY"; FAILED=1; fi

# ---- 2. the learner path -----------------------------------------------------------------------------------------
say "== 2. the learner path, from the starting files"
B c01 0 'PASS restore-m23' <<'EOF'
make restore-m23
EOF
B c02 0 'Marlow Pumps wants a purchasing agent' <<'EOF'
uv run fde message purchasing kickoff
EOF
start_bg c03 m23-mocks
wait_for http://127.0.0.1:8612/health 90 || { say "FAIL m23-cloud: the ERP did not start"; tail -5 "$OUT/c03.out" | tee -a "$SUMMARY"; exit 1; }

# Part A: the second customer's pack
B c04 0 'PO-20101' <<'EOF'
curl -s -H 'Authorization: Bearer lab-erp-token-not-real' 'http://127.0.0.1:8612/purchase-orders?limit=2' | jq
EOF
B c05 0 'PASS practical-pack' <<'EOF'
uv run python -m app.practical pack
EOF

# Part B: the first interview
B c06 0 'I am not sure what you mean' <<'EOF'
uv run fde ask purchasing imran "How is it going?"
EOF
B c07 0 'weekly reorder' <<'EOF'
uv run fde ask purchasing imran "What decision costs you the most?"
EOF
B c08 0 'counts in cases' <<'EOF'
uv run fde ask purchasing imran "What unit do you count quantities in when you order?"
EOF
B c09 0 '400,000 rupees' <<'EOF'
uv run fde ask purchasing imran "What is your spending limit?"
EOF
B c10 0 'PASS practical-facts' <<'EOF'
uv run python -m app.practical facts
EOF

# Part C: the third source, with what you already have
B c11 0 'created deliverables/purchasing/profiles/erp.toml' <<'EOF'
uv run python -m app.practical init
EOF
B c12 1 'FAIL practical-profile: erp has 16 blank settings' <<'EOF'
uv run python -m app.practical profile erp
EOF
E e1 "deliverables/purchasing/profiles/erp.toml replaced by labs/m23/solution/deliverables/purchasing/profiles/erp.toml (the 16 blanks filled in)"
cp "$SOL/profiles/erp.toml" "$DEL/profiles/erp.toml"
B c13 0 'PASS practical-profile: erp: 26 settings' <<'EOF'
uv run python -m app.practical profile erp
EOF
B c14 0 '6 passed' <<'EOF'
uv run pytest app/tests/test_practical_contract.py -vv --tb=no -rN
EOF
B c15 0 'numbers add up: yes' <<'EOF'
uv run python -m app.practical run erp
EOF
B c16 0 'PASS practical-limits' <<'EOF'
uv run python -m app.practical limits
EOF

# Part D: the decision and the acceptance test
B c17 0 'PASS practical-baseline' <<'EOF'
uv run python -m app.practical baseline
EOF
B c18 0 'created deliverables/purchasing/acceptance-test.md' <<'EOF'
uv run fde doc new acceptance-test purchasing
EOF
E e2 "deliverables/purchasing/acceptance-test.md written as the first, vague draft (Buying / Fewer stockouts / It works better than now / Pieces / Enough to run the plant)"
cat > "$DEL/acceptance-test.md" <<'EOF'
# Acceptance test

## Decision to improve
Buying

## Measure
Fewer stockouts

## Pass condition
It works better than now

## Unit of measure
Pieces

## Budget limit
Enough to run the plant
EOF
B c19 1 'FAIL practical-accept: 6 of 8 rules not met' <<'EOF'
uv run python -m app.practical accept
EOF
E e3 "deliverables/purchasing/acceptance-test.md replaced by labs/m23/solution/deliverables/purchasing/acceptance-test.md (the specific test)"
cp "$SOL/acceptance-test.md" "$DEL/acceptance-test.md"
B c20 0 'PASS practical-accept: 8 of 8 rules met' <<'EOF'
uv run python -m app.practical accept
EOF

# Part E: the twelve hours
B c21 0 'created deliverables/purchasing/plan-12h.md' <<'EOF'
uv run fde doc new plan-12h purchasing
EOF
E e4 "deliverables/purchasing/plan-12h.md replaced by labs/m23/solution/deliverables/purchasing/plan-12h.md (a task in each block)"
cp "$SOL/plan-12h.md" "$DEL/plan-12h.md"
B c22 0 'PASS practical-plan: 5 blocks' <<'EOF'
uv run python -m app.practical plan
EOF

# Part F: the check (the ERP stays up: the check needs it)
B c23 0 'PASS m23-capstone' <<'EOF'
make m23-check
EOF
diff -rq -x __pycache__ -x .pytest_cache -x '*.pyc' -x .env "$LAB/app" "$LABS/m23/solution/app" 2>&1 | tee -a "$SUMMARY"

# Optional: the practical and the self-assessment
say "== optional: the practical and the self-assessment"
B o1 0 'PASS practical-brief' <<'EOF'
uv run python -m app.practical brief
EOF
B o2 0 'PASS fault-erp' <<'EOF'
uv run fde fault erp schema_change
EOF
B o3 0 'numbers add up: yes' <<'EOF'
uv run python -m app.practical run erp
EOF
B o4 0 'PASS fault-erp' <<'EOF'
uv run fde fault erp off
EOF
B o5 0 'created deliverables/purchasing/self-assessment.md' <<'EOF'
uv run fde doc new self-assessment purchasing
EOF
E e5 "deliverables/purchasing/self-assessment.md replaced by labs/m23/solution/deliverables/purchasing/self-assessment.md (the table filled in)"
cp "$SOL/self-assessment.md" "$DEL/self-assessment.md"
B o6 0 'PASS practical-score' <<'EOF'
uv run python -m app.practical score
EOF

# ---- 3. teardown (not on the page: the proof run leaves nothing behind) --------------------------------------------
say "== 3. teardown"
stop_bg c03
( cd "$LAB" && "${SCRUB[@]}" make restore-m23 ) > "$OUT/restore.out" 2>&1
say "restore-m23: $(tail -1 "$OUT/restore.out")"
for p in 5460 8600 8610 8611 8612 8613; do nc -z 127.0.0.1 "$p" 2>/dev/null && { say "FAIL m23-cloud: port $p is still busy"; FAILED=1; }; done

# ---- 4. the machine checks ----------------------------------------------------------------------------------------
say "== 4. checks.json and optional.checks.json (each run from the repository root)"
python3 - "$ROOT" "$OUT" "$LABS/m23/checks.json" "$LABS/m23/optional.checks.json" >> "$SUMMARY" <<'PY'
import json, os, re, subprocess, sys
root, out, *files = sys.argv[1:]
env = {"HOME": os.environ["HOME"], "PATH": os.environ["PATH"], "TERM": "dumb", "LANG": "C.UTF-8"}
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

if [ "$FAILED" = 0 ]; then say "PASS m23-cloud: every block ended as expected and every check passed"; exit 0; fi
say "FAIL m23-cloud: see the lines above marked UNEXPECTED, FAIL or lacks"
exit 1
