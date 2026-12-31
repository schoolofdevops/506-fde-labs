#!/usr/bin/env bash
# Module 21 end-to-end run on a fresh Linux VM, with no interaction and no secrets.
#
# What it does, in order (all from the module 21 starting files):
#   1. starter checks         run_check.sh start core   (the documented failures are expected)
#   2. the learner path       every command of the lab page in order, under its block id (c01..c19, e1..e4, o1..o7),
#                             applying the reference solution one edit at a time where the page asks for an edit
#   3. teardown               stops the services it started, docker compose down, make restore-m21
#   4. the machine checks     every entry of labs/m21/checks.json and labs/m21/optional.checks.json
#
# Needs: bash, python3, git, curl, jq, docker with the compose plugin (the daemon running), uv, make, nc.
# Needs ports 5460, 8600, 8610 and 8613 free. Starts the lab database with docker compose (project in labs/fde-lab).
# Sends no secrets: every command runs as  env -i HOME PATH TERM=dumb LANG=C.UTF-8  (plus DOCKER_HOST, XDG_RUNTIME_DIR,
# DOCKER_CONFIG and DOCKER_CONTEXT only when they are already set, by name, so docker can find its daemon).
# Run it after the module 19 and module 20 runs on the same VM: module 21 starts from the module 20 solution tree.
#
# Usage (from any folder, with a copy of the repository's labs/ tree next to it):
#     labs/m21/tools/cloud_run.sh [OUTPUT_DIR]          default OUTPUT_DIR: ./m21-cloud-out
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
SOL="$LABS/m21/solution"
OUT="$(mkdir -p "${1:-./m21-cloud-out}" && cd "${1:-./m21-cloud-out}" && pwd)"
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
  command -v "$t" >/dev/null 2>&1 || { say "SKIP m21-cloud: $t is not installed"; exit 2; }
done
"${SCRUB[@]}" docker compose version >/dev/null 2>&1 || { say "SKIP m21-cloud: docker compose is not available"; exit 2; }
"${SCRUB[@]}" docker info >/dev/null 2>&1 || { say "SKIP m21-cloud: the docker daemon is not running"; exit 2; }
for p in 5460 8600 8610 8613; do
  nc -z 127.0.0.1 "$p" 2>/dev/null && { say "SKIP m21-cloud: port $p is already in use"; exit 2; }
done
[ -d "$LAB/app" ] && [ -d "$SOL/app" ] || { say "SKIP m21-cloud: run this from a copy of the repository that has labs/fde-lab and labs/m21"; exit 2; }
say "m21 cloud run, $(date -u +%Y-%m-%dT%H:%M:%SZ), $(uname -sm), docker $("${SCRUB[@]}" docker version --format '{{.Server.Version}}' 2>/dev/null), uv $(uv --version | cut -d' ' -f2), python $("${SCRUB[@]}" bash -c "cd '$LAB' && uv run python --version" 2>/dev/null | cut -d' ' -f2)"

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

# edit_runbook <which>   what the learner does by hand in deliverables/support/runbook.md
#   fix      the owner, the name of step 3, and the new step 11 (the rollback), as the page shows them
#   step6    the three lines of step 6 become the command an administrator may run
#   vendor6  step 6 as the vendor wrote it (the optional section: a grant instead of a change)
edit_runbook() {
  python3 - "$LAB/deliverables/support/runbook.md" "$1" <<'PY'
import re, sys
path, which = sys.argv[1:]
text = open(path).read()
if which == "fix":
    text = text.replace("## Owner\n\ndmitri", "## Owner\n\nkenji", 1)
    text = text.replace("app.observe summary", "app.observe report", 1)
    step = ('### Step 11. Roll back the release\n\n- topic: rollback\n- run: uv run python -m app.release rollback --reason "reverse demo"\n'
            '- expect: rolled back: stage\n- if it fails: check the database is running. A rollback puts the release back to the evidence panel only '
            'and switches generation off; turn it on again (step 8) only when Anjali agrees.\n\n')
    text = text.replace("## Escalation routes", step + "## Escalation routes", 1)
elif which == "step6":
    text = text.replace("- run: uv run python -m app.release traffic --as tomas\n- expect: pages opened as tomas\n- if it fails: check that generation is on (step 8) and that the stage is not replay.",
                        "- run: uv run python -m app.release status\n- expect: generation switch\n- if it fails: check the database is running, then run it again.", 1)
elif which == "vendor6":
    text = text.replace("- run: uv run python -m app.release status\n- expect: generation switch\n- if it fails: check the database is running, then run it again.",
                        "- run: uv run python -m app.release traffic --as tomas\n- expect: pages opened as tomas\n- if it fails: check that generation is on (step 8) and that the stage is not replay.", 1)
open(path, "w").write(text)
PY
}

# edit_owners   what the learner does by hand in deliverables/support/ownership.toml: the two vendor names become Corvane people
edit_owners() {
  python3 - "$LAB/deliverables/support/ownership.toml" <<'PY'
import sys
path = sys.argv[1]
text = open(path).read()
text = text.replace('backup = "dmitri"', 'backup = "kenji"', 1)
text = text.replace('owner = "dmitri"\nbackup = "tomas"\nreached = "the vendor\'s engagement channel"',
                    'owner = "kenji"\nbackup = "tomas"\nreached = "support-tools chat channel, then the IT desk line"', 1)
assert "dmitri" not in text
open(path, "w").write(text)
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
  stop_bg o6r
  stop_bg c05
  stop_bg c04
  ( cd "$LAB" && "${SCRUB[@]}" docker compose down ) >/dev/null 2>&1
}
trap cleanup EXIT

# ---- 1. the starter checks ---------------------------------------------------------------------------------------
say "== 1. starter checks (failures are expected here)"
( cd "$ROOT" && "$LABS/m21/run_check.sh" start core ) > "$OUT/start-core.out" 2>&1
rc=$?; echo "$rc" > "$OUT/start-core.exit"; echo "labs/m21/run_check.sh start core" > "$OUT/start-core.cmd"
want="FAIL m21-handover: not yet right: tests, runbook, drill, ownership, pack"
if [ "$rc" = 1 ] && grep -qF -- "$want" "$OUT/start-core.out"; then say "starter core: exit 1, as documented ($want)"
else say "starter core: UNEXPECTED exit $rc"; tail -3 "$OUT/start-core.out" | tee -a "$SUMMARY"; FAILED=1; fi

# ---- 2. the learner path -----------------------------------------------------------------------------------------
say "== 2. the learner path, from the starting files"
B c01 0 'PASS restore-m21' <<'EOF'
make restore-m21
EOF
B c02 0 'migrated: app.practice_cases' <<'EOF'
make m21-migrate
EOF
B c03 0 'Kenji runs the assistant|from Monday the assistant belongs to my team' <<'EOF'
uv run fde message support handover
EOF
start_bg c04 m21-mocks
wait_for http://127.0.0.1:8610/health 90 && wait_for http://127.0.0.1:8613/health 90 || { say "FAIL m21-cloud: the mocks did not start"; tail -5 "$OUT/c04.out" | tee -a "$SUMMARY"; exit 1; }
start_bg c05 m21-app
wait_for http://127.0.0.1:8600/health 90 || { say "FAIL m21-cloud: the page did not start"; tail -5 "$OUT/c05.out" | tee -a "$SUMMARY"; exit 1; }
B c06 0 'numbers add up: yes' <<'EOF'
uv run python -m app.connector sync --full
EOF

# Part A: what the application recorded
B c07 0 '560 cases in weeks 1 to 8' <<'EOF'
uv run python -m app.metrics load
EOF

# Part B: can this role run this step, test first
B c08 1 '9 failed, 4 passed' <<'EOF'
uv run pytest app/tests/test_handover_rules.py --tb=no
EOF
E e1 "app/handover/rules.py replaced by labs/m21/solution/app/handover/rules.py (the function body)"
cp "$SOL/app/handover/rules.py" "$LAB/app/handover/rules.py"
sleep 3   # the page reloads when a file under app/ changes
B c09 0 '13 passed' <<'EOF'
uv run pytest app/tests/test_handover_rules.py --tb=no
EOF

# Part C: the reverse demo
B c10 0 'created deliverables/support/runbook.md' <<'EOF'
uv run fde doc new runbook support
EOF
B c11 1 'FAIL handover-drill: 4 problems' <<'EOF'
uv run python -m app.handover drill
EOF
E e2 "runbook: the owner becomes kenji, step 3 names app.observe report, and step 11 (the rollback) is added"
edit_runbook fix
B c12 1 'FAIL handover-drill: 1 problem;' <<'EOF'
uv run python -m app.handover drill
EOF
E e3 "runbook: step 6 runs app.release status and expects generation switch"
edit_runbook step6
B c13 0 'PASS handover-drill: kenji ran 11 of 11 steps' <<'EOF'
uv run python -m app.handover drill
EOF
if diff -q "$LAB/deliverables/support/runbook.md" "$SOL/deliverables/support/runbook.md" >/dev/null; then say "runbook equals the reference"
else say "runbook DIFFERS from the reference"; diff "$LAB/deliverables/support/runbook.md" "$SOL/deliverables/support/runbook.md" | tee -a "$SUMMARY"; FAILED=1; fi
B c14 0 'PASS doc-runbook' <<'EOF'
uv run fde doc check runbook support
EOF

# Part D: who owns what
B c15 0 'created deliverables/support/ownership.toml' <<'EOF'
uv run python -m app.handover init
EOF
B c16 1 'FAIL handover-owners: 2 problems' <<'EOF'
uv run python -m app.handover owners
EOF
E e4 "ownership: the two Quillstone names become Corvane people"
edit_owners
B c17 0 'PASS handover-owners' <<'EOF'
uv run python -m app.handover owners
EOF
if diff -q "$LAB/deliverables/support/ownership.toml" "$SOL/deliverables/support/ownership.toml" >/dev/null; then say "ownership file equals the reference"
else say "ownership file DIFFERS from the reference"; diff "$LAB/deliverables/support/ownership.toml" "$SOL/deliverables/support/ownership.toml" | tee -a "$SUMMARY"; FAILED=1; fi

# Part E: the pack and the check
B c18 0 'PASS handover-pack' <<'EOF'
uv run python -m app.handover pack
EOF
say "core path: the files now equal the reference (the check below needs port 8600, so the page is stopped first):"
stop_bg c05
B c19 0 'PASS m21-handover' <<'EOF'
make m21-check
EOF
# the check must leave your data as it found it: the funnel agrees again (the release log, the spans and the stored sessions)
B c19r 0 '12 of 21 in the stored sessions: they agree' <<'EOF'
uv run python -m app.metrics funnel
EOF
diff -rq -x __pycache__ -x .pytest_cache -x '*.pyc' -x .env "$LAB/app" "$SOL/app" 2>&1 | tee -a "$SUMMARY"

# Optional: plan the reverse demo, and the handover note (the check loads the observation and the practice weeks again before it exits; these need no page)
say "== optional: the reverse demo plan and the handover note"
B o1 0 'created deliverables/support/drill-plan.md' <<'EOF'
uv run fde doc new drill-plan support
EOF
E e5 "the plan written: labs/m21/solution/deliverables/support/drill-plan.md copied to labs/fde-lab/deliverables/support/"
cp "$SOL/deliverables/support/drill-plan.md" "$LAB/deliverables/support/drill-plan.md"
B o2 0 'PASS doc-drill-plan' <<'EOF'
uv run fde doc check drill-plan support
EOF
B o3 0 'created deliverables/support/handover-note.md' <<'EOF'
uv run fde doc new handover-note support
EOF
E e6 "the note written: labs/m21/solution/deliverables/support/handover-note.md copied to labs/fde-lab/deliverables/support/"
cp "$SOL/deliverables/support/handover-note.md" "$LAB/deliverables/support/handover-note.md"
B o4 0 'PASS doc-handover-note' <<'EOF'
uv run fde doc check handover-note support
EOF
B o5 0 'handover note \(optional\).*present' <<'EOF'
uv run python -m app.handover pack
EOF

# Optional: a grant instead of a change (needs the page again)
say "== optional: a narrow grant instead of a change"
start_bg o6r m21-app   # its own id, so the capture of c05 (the page's first start) is not overwritten
wait_for http://127.0.0.1:8600/health 90 || { say "FAIL m21-cloud: the page did not start for the grant section"; tail -5 "$OUT/o6r.out" | tee -a "$SUMMARY"; exit 1; }
E e7 "runbook: step 6 back to app.release traffic --as tomas, and deliverables/support/grants.toml written (labs/m21/solution/optional/grants.toml)"
edit_runbook vendor6
cp "$SOL/optional/grants.toml" "$LAB/deliverables/support/grants.toml"
B o6 0 'PASS handover-drill: kenji ran 11 of 11 steps' <<'EOF'
uv run python -m app.handover drill
EOF
B o7 0 'PASS handover-drill: dmitri ran 11 of 11 steps' <<'EOF'
uv run python -m app.handover drill --as dmitri
EOF
stop_bg o6r

# ---- 3. teardown (not on the page: the proof run leaves nothing behind) --------------------------------------------
say "== 3. teardown"
stop_bg c04
( cd "$LAB" && "${SCRUB[@]}" docker compose down ) > "$OUT/teardown.out" 2>&1
say "docker compose down: exit $?"
( cd "$LAB" && "${SCRUB[@]}" make restore-m21 ) > "$OUT/restore.out" 2>&1
say "restore-m21: $(tail -1 "$OUT/restore.out")"
for p in 5460 8600 8610 8613; do nc -z 127.0.0.1 "$p" 2>/dev/null && { say "FAIL m21-cloud: port $p is still busy"; FAILED=1; }; done

# ---- 4. the machine checks ----------------------------------------------------------------------------------------
say "== 4. checks.json and optional.checks.json (each run from the repository root)"
python3 - "$ROOT" "$OUT" "$LABS/m21/checks.json" "$LABS/m21/optional.checks.json" >> "$SUMMARY" <<'PY'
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

if [ "$FAILED" = 0 ]; then say "PASS m21-cloud: every block ended as expected and every check passed"; exit 0; fi
say "FAIL m21-cloud: see the lines above marked UNEXPECTED, FAIL or lacks"
exit 1
