#!/usr/bin/env bash
# Module 25 end-to-end run on a fresh Linux VM, with no interaction and no secrets.
#
# What it does, in order (all from the module 25 starting files):
#   1. starter checks         run_check.sh start core   (the documented failures are expected)
#   2. the learner path       every command of the lab page in order, under its block id (c01..c17, e1..e6, o1..o7, e7, e8),
#                             applying the reference files one edit at a time where the page asks for an edit
#   3. teardown               make restore-m25 (removes your clock record and the four documents; keeps case-study/ and the module 23 files)
#   4. the machine checks     every entry of labs/m25/checks.json and labs/m25/optional.checks.json
#
# Needs: bash, python3, uv, make, jq, nc. Module 25 starts NO service: no docker, no database, no ERP, no network. Sends no secrets: every command runs as
#   env -i HOME PATH TERM=dumb LANG=C.UTF-8.
# Run it after the module 23 and 24 runs on the same VM are finished: module 25 starts from the module 24 solution tree. It needs nothing of their files.
#
# Usage (from any folder, with a copy of the repository's labs/ tree next to it):
#     labs/m25/tools/cloud_run.sh [OUTPUT_DIR]          default OUTPUT_DIR: ./m25-cloud-out
# Output: OUTPUT_DIR/<block-id>.cmd   the command (or, for an edit, what was applied)
#         OUTPUT_DIR/<block-id>.out   its real output, stdout and stderr together
#         OUTPUT_DIR/<block-id>.exit  its exit code
#         OUTPUT_DIR/summary.txt      every block result, every check result with exit code, and the final verdict
# Exit 0 only when every block ended as expected and every check passed. Exit 1 on an unexpected result, 2 when it could not start (missing tool).
set -u

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
LABS="$(cd "$HERE/../.." && pwd)"
ROOT="$(cd "$LABS/.." && pwd)"
LAB="$LABS/fde-lab"
REF="$LABS/m25/solution"
DEL="$LAB/deliverables/purchasing"
OUT="$(mkdir -p "${1:-./m25-cloud-out}" && cd "${1:-./m25-cloud-out}" && pwd)"
SUMMARY="$OUT/summary.txt"
FAILED=0

: > "$SUMMARY"
say() { echo "$*" | tee -a "$SUMMARY"; }

# ---- the scrubbed environment ----------------------------------------------------------------------------------
SCRUB=(env -i HOME="$HOME" PATH="$PATH" TERM=dumb LANG=C.UTF-8)

# ---- preflight ---------------------------------------------------------------------------------------------------
for t in bash python3 uv make jq nc; do
  command -v "$t" >/dev/null 2>&1 || { say "SKIP m25-cloud: $t is not installed"; exit 2; }
done
[ -d "$LAB/app" ] && [ -d "$LABS/m25/solution/app" ] && [ -d "$LABS/m25/start/app" ] || { say "SKIP m25-cloud: run this from a copy of the repository that has labs/fde-lab and labs/m25"; exit 2; }
say "m25 cloud run, $(date -u +%Y-%m-%dT%H:%M:%SZ), $(uname -sm), uv $(uv --version | cut -d' ' -f2), jq $(jq --version), python3 $(python3 --version | cut -d' ' -f2), lab python $("${SCRUB[@]}" bash -c "cd '$LAB' && uv run python --version" 2>/dev/null | cut -d' ' -f2)"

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

# ---- 1. the starter checks ---------------------------------------------------------------------------------------
say "== 1. starter checks (failures are expected here)"
( cd "$ROOT" && "$LABS/m25/run_check.sh" start core ) > "$OUT/start-core.out" 2>&1
rc=$?; echo "$rc" > "$OUT/start-core.exit"; echo "labs/m25/run_check.sh start core" > "$OUT/start-core.cmd"
want="FAIL m25-interview: not yet right: exercise, regression, explain, plan, timer"
if [ "$rc" = 1 ] && grep -qF -- "$want" "$OUT/start-core.out"; then say "starter core: exit 1, as documented ($want)"
else say "starter core: UNEXPECTED exit $rc"; tail -3 "$OUT/start-core.out" | tee -a "$SUMMARY"; FAILED=1; fi

# ---- 2. the learner path -----------------------------------------------------------------------------------------
say "== 2. the learner path, from the starting files"
B c01 0 'PASS restore-m25' <<'EOF'
make restore-m25
EOF
B c02 0 'Today is the timed exercise' <<'EOF'
uv run fde message purchasing interview
EOF

# Part A: start the clock and read the failure
B c03 0 'PASS interview-timer: started' <<'EOF'
uv run python -m app.interview timer start
EOF
B c04 1 '2 failed, 4 passed' <<'EOF'
uv run pytest app/tests/test_exercise_orders.py --tb=short
EOF
B c05 0 '"expedited": "N"' <<'EOF'
uv run python -m app.exercise answer | jq '.orders[0]'
EOF
B c06 0 '"expedited": false' <<'EOF'
uv run python -m app.exercise answer --old | jq '.orders[0]'
EOF

# Part B: a test of your own, first
E e1 "app/tests/test_exercise_mine.py created from labs/m25/solution/app/tests/test_exercise_mine.py (the learner's test)"
cp "$REF/app/tests/test_exercise_mine.py" "$LAB/app/tests/test_exercise_mine.py"
B c07 1 '1 failed' <<'EOF'
uv run pytest app/tests/test_exercise_mine.py --tb=short
EOF

# Part C: the fix
E e2 "app/exercise/orders.py replaced by labs/m25/solution/app/exercise/orders.py (read_flag added, read_order calls it)"
cp "$REF/app/exercise/orders.py" "$LAB/app/exercise/orders.py"
B c08 0 '7 passed' <<'EOF'
uv run pytest app/tests/test_exercise_mine.py app/tests/test_exercise_orders.py --tb=short
EOF
B c09 0 'PASS exercise-report' <<'EOF'
uv run python -m app.exercise report
EOF
B c10 0 'PASS interview-timer: stopped after' <<'EOF'
uv run python -m app.interview timer stop
EOF

# Part D: explain the failing test, in your own words
B c11 0 'created deliverables/purchasing/test-explanation.md' <<'EOF'
uv run fde doc new test-explanation purchasing
EOF
E e3 "deliverables/purchasing/test-explanation.md: the first draft (There was a bug in the code that reads the answer. I fixed the bug.)"
cat > "$DEL/test-explanation.md" <<'EOF'
# Explanation of the failing test

## What failed
A test failed with a wrong number.

## Why it failed
There was a bug in the code that reads the answer.

## The fix
I fixed the bug.

## How I know
The tests pass now.
EOF
B c12 1 'FAIL interview-explain: 5 of 5 rules not met' <<'EOF'
uv run python -m app.interview explain
EOF
E e4 "deliverables/purchasing/test-explanation.md replaced by labs/m25/solution/deliverables/purchasing/test-explanation.md"
cp "$REF/deliverables/purchasing/test-explanation.md" "$DEL/test-explanation.md"
B c13 0 'PASS interview-explain: 5 of 5 rules met' <<'EOF'
uv run python -m app.interview explain
EOF

# Part E: the 30/60/90-day plan
B c14 0 'created deliverables/purchasing/plan-30-60-90.md' <<'EOF'
uv run fde doc new plan-30-60-90 purchasing
EOF
E e5 "deliverables/purchasing/plan-30-60-90.md: the first draft (learn the product, owner the team, TBD, me)"
cat > "$DEL/plan-30-60-90.md" <<'EOF'
# 30/60/90-day plan

## Days 1 to 30
Outcome: Learn the product and get to know the team.
Owner: The team

## Days 31 to 60
Outcome: Start working on a pilot.
Owner: TBD

## Days 61 to 90
Outcome: Hand things over.
Owner: Me
EOF
B c15 1 'FAIL interview-plan: 2 of 5 rules not met' <<'EOF'
uv run python -m app.interview plan
EOF
E e6 "deliverables/purchasing/plan-30-60-90.md replaced by labs/m25/solution/deliverables/purchasing/plan-30-60-90.md"
cp "$REF/deliverables/purchasing/plan-30-60-90.md" "$DEL/plan-30-60-90.md"
B c16 0 'PASS interview-plan: 5 of 5 rules met' <<'EOF'
uv run python -m app.interview plan
EOF

# Part F: the check
B c17 0 'PASS m25-interview' <<'EOF'
make m25-check
EOF
diff -rq -x __pycache__ -x .pytest_cache -x '*.pyc' -x .env "$LAB/app" "$LABS/m25/solution/app" 2>&1 | tee -a "$SUMMARY"

# Optional: the role-play and the design review
say "== optional: the discovery role-play and the system design review"
B o1 0 'PASS interview-roleplay: started' <<'EOF'
uv run python -m app.interview roleplay start
EOF
B o2 0 'logged in' <<'EOF'
for q in "Which decision hurts the most?" "How are quantities counted, in cases or pieces?" "What is your spending limit?"; do uv run fde ask purchasing imran "$q"; done
EOF
B o3 0 'logged in' <<'EOF'
for q in "What does a typical day look like?" "What would convince you it works?"; do uv run fde ask purchasing imran "$q"; done
EOF
B o4 0 'created deliverables/purchasing/discovery-readback.md' <<'EOF'
uv run fde doc new discovery-readback purchasing
EOF
E e7 "deliverables/purchasing/discovery-readback.md replaced by labs/m25/solution/deliverables/purchasing/discovery-readback.md"
cp "$REF/deliverables/purchasing/discovery-readback.md" "$DEL/discovery-readback.md"
B o5 0 'PASS interview-roleplay: 5 of 5 rules met' <<'EOF'
uv run python -m app.interview roleplay
EOF
B o6 0 'created deliverables/purchasing/design-review.md' <<'EOF'
uv run fde doc new design-review purchasing
EOF
E e8 "deliverables/purchasing/design-review.md replaced by labs/m25/solution/deliverables/purchasing/design-review.md"
cp "$REF/deliverables/purchasing/design-review.md" "$DEL/design-review.md"
B o7 0 'PASS interview-design: 4 of 4 rules met' <<'EOF'
uv run python -m app.interview design
EOF

# ---- 3. teardown (not on the page: the proof run leaves nothing behind) --------------------------------------------
say "== 3. teardown"
( cd "$LAB" && "${SCRUB[@]}" make restore-m25 ) > "$OUT/restore.out" 2>&1
say "restore-m25: $(tail -1 "$OUT/restore.out")"
if diff -rq -x __pycache__ -x .pytest_cache -x '*.pyc' -x .env "$LAB/app" "$LABS/m25/start/app" >/dev/null 2>&1; then say "app equals m25/start after restore"; else say "FAIL m25-cloud: app does not equal m25/start after restore"; FAILED=1; fi
for p in 5460 8600 8610 8611 8612 8613; do nc -z 127.0.0.1 "$p" 2>/dev/null && { say "FAIL m25-cloud: port $p is busy (module 25 starts nothing: another run left it)"; FAILED=1; }; done

# ---- 4. the machine checks ----------------------------------------------------------------------------------------
say "== 4. checks.json and optional.checks.json (each run from the repository root)"
python3 - "$ROOT" "$OUT" "$LABS/m25/checks.json" "$LABS/m25/optional.checks.json" >> "$SUMMARY" <<'PY'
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

if [ "$FAILED" = 0 ]; then say "PASS m25-cloud: every block ended as expected and every check passed"; exit 0; fi
say "FAIL m25-cloud: see the lines above marked UNEXPECTED, FAIL or lacks"
exit 1
