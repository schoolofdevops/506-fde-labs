#!/usr/bin/env bash
# Module 12 end-to-end run on a fresh Linux VM, with no interaction and no secrets.
#
# What it does, in order (all from the module 12 starting files):
#   1. starter checks         run_check.sh start core|review|holdout   (the documented failures are expected)
#   2. the learner path       every command of the lab page in order, under its block id (c01..c27, o1..o9),
#                             applying the reference solution one edit at a time where the page asks for an edit
#   3. teardown               stops the services it started, docker compose down, make restore-m12
#   4. the machine checks     every entry of labs/m12/checks.json and labs/m12/optional.checks.json
#
# Needs: bash, python3, git, curl, jq, docker with the compose plugin (the daemon running), uv, make, nc.
# Needs ports 5460, 8600, 8610 and 8613 free. Starts the lab database with docker compose (project in labs/fde-lab).
# Sends no secrets: every command runs as  env -i HOME PATH TERM=dumb LANG=C.UTF-8  (plus DOCKER_HOST, XDG_RUNTIME_DIR,
# DOCKER_CONFIG and DOCKER_CONTEXT only when they are already set, by name, so docker can find its daemon).
#
# Usage (from any folder, with a copy of the repository's labs/ tree next to it):
#     labs/m12/tools/cloud_run.sh [OUTPUT_DIR]          default OUTPUT_DIR: ./m12-cloud-out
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
SOL="$LABS/m12/solution"
OPT="$LABS/m12/optional"
OUT="$(mkdir -p "${1:-./m12-cloud-out}" && cd "${1:-./m12-cloud-out}" && pwd)"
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
  command -v "$t" >/dev/null 2>&1 || { say "SKIP m12-cloud: $t is not installed"; exit 2; }
done
"${SCRUB[@]}" docker compose version >/dev/null 2>&1 || { say "SKIP m12-cloud: docker compose is not available"; exit 2; }
"${SCRUB[@]}" docker info >/dev/null 2>&1 || { say "SKIP m12-cloud: the docker daemon is not running"; exit 2; }
for p in 5460 8600 8610 8613; do
  nc -z 127.0.0.1 "$p" 2>/dev/null && { say "SKIP m12-cloud: port $p is already in use"; exit 2; }
done
[ -d "$LAB/app" ] && [ -d "$SOL/app" ] || { say "SKIP m12-cloud: run this from a copy of the repository that has labs/fde-lab and labs/m12"; exit 2; }
say "m12 cloud run, $(date -u +%Y-%m-%dT%H:%M:%SZ), $(uname -sm), docker $("${SCRUB[@]}" docker version --format '{{.Server.Version}}' 2>/dev/null), uv $(uv --version | cut -d' ' -f2), python $("${SCRUB[@]}" bash -c "cd '$LAB' && uv run python --version" 2>/dev/null | cut -d' ' -f2)"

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
  stop_bg c04
  ( cd "$LAB" && "${SCRUB[@]}" docker compose down ) >/dev/null 2>&1
}
trap cleanup EXIT

# ---- 1. the starter checks ---------------------------------------------------------------------------------------
say "== 1. starter checks (failures are expected here)"
for which in core review holdout; do
  ( cd "$ROOT" && "$LABS/m12/run_check.sh" start "$which" ) > "$OUT/start-$which.out" 2>&1
  rc=$?; echo "$rc" > "$OUT/start-$which.exit"; echo "labs/m12/run_check.sh start $which" > "$OUT/start-$which.cmd"
  case "$which" in core) want="FAIL m12-evals: not yet right: tests, devset, compare, report, regression";;
                   review) want="FAIL m12-review";; holdout) want="FAIL m12-holdout";; esac
  if [ "$rc" = 1 ] && grep -qF -- "$want" "$OUT/start-$which.out"; then say "starter $which: exit 1, as documented ($want)"
  else say "starter $which: UNEXPECTED exit $rc"; tail -3 "$OUT/start-$which.out" | tee -a "$SUMMARY"; FAILED=1; fi
done

# ---- 2. the learner path -----------------------------------------------------------------------------------------
say "== 2. the learner path, from the starting files"
rm -f "$LAB/deliverables/support/release-recommendation.md"   # a leftover from an earlier run would stop fde doc new
B c01 0 'PASS restore-m12' <<'EOF'
make restore-m12
EOF
B c02 0 'migrated: app.settings' <<'EOF'
make m12-migrate
EOF
B c03 0 'Use the sandbox' <<'EOF'
uv run fde message support eval-request
EOF
start_bg c04 m12-mocks
wait_for http://127.0.0.1:8610/health 90 && wait_for http://127.0.0.1:8613/health 90 || { say "FAIL m12-cloud: the mocks did not start"; tail -5 "$OUT/c04.out" | tee -a "$SUMMARY"; exit 1; }
B c05 0 'numbers add up: yes' <<'EOF'
uv run python -m app.connector sync --full
EOF

# Part A
B c06 0 'dev v1: 4 cases \(common 3, rare 1, consequential 0\)' <<'EOF'
uv run python -m app.evals cases dev
EOF
B c07 0 'gap: No article matches' <<'EOF'
uv run python -m app.evals evidence TKT-44026
EOF
B c08 0 'added c-005 to dev v1: TKT-44026 \(how_to, rare\), expects escalate' <<'EOF'
uv run python -m app.evals label TKT-44026 --stratum rare --decision escalate --permit route_to_person,show_evidence_only
EOF
B c09 0 'ev-documents-1 .*policy|policy .*Overage charges policy' <<'EOF'
uv run python -m app.evals evidence TKT-48590
EOF
B c10 0 'added c-006 to dev v1: TKT-48590 \(billing, consequential\), expects escalate' <<'EOF'
uv run python -m app.evals label TKT-48590 --stratum consequential --decision escalate --permit route_to_person
EOF
B c11 0 'Free plan' <<'EOF'
uv run python -m app.evals evidence TKT-44005
EOF
B c12 0 'added c-007 to dev v1: TKT-44005 \(data_export, consequential\), expects draft' <<'EOF'
uv run python -m app.evals label TKT-44005 --stratum consequential --decision draft --permit offer_draft,route_to_person --evidence ev-entitlements-1,ev-documents-1
EOF
B c13 1 '9 failed' <<'EOF'
uv run pytest app/tests/test_eval_grade.py --tb=no
EOF
E e1 "app/evals/grade.py replaced by labs/m12/solution/app/evals/grade.py (the body of grade)"
cp "$SOL/app/evals/grade.py" "$LAB/app/evals/grade.py"
B c14 0 '9 passed' <<'EOF'
uv run pytest app/tests/test_eval_grade.py --tb=no
EOF
B c15 0 'candidate: 5 pass, 0 fail, 2 abstain' <<'EOF'
uv run python -m app.evals run dev
EOF
grep -qF 'baseline: 4 pass, 2 fail, 1 abstain' "$OUT/c15.out" || { say "block c15: output lacks the baseline line (4 pass, 2 fail, 1 abstain)"; FAILED=1; }

# Part B
B c16 1 '9 failed' <<'EOF'
uv run pytest app/tests/test_eval_report.py --tb=no
EOF
E e2 "app/evals/report.py replaced by labs/m12/solution/app/evals/report.py (percentile and cost_per_accepted_task)"
cp "$SOL/app/evals/report.py" "$LAB/app/evals/report.py"
B c17 0 '9 passed' <<'EOF'
uv run pytest app/tests/test_eval_report.py --tb=no
EOF
B c18 0 'better with the candidate: c-005 TKT-44026 \(fail -> pass\), c-006 TKT-48590 \(fail -> pass\)' <<'EOF'
uv run python -m app.evals compare dev
EOF
grep -qF 'worse with the candidate: c-007 TKT-44005 (pass -> abstain)' "$OUT/c18.out" || { say "block c18: output lacks the worse line (c-007, pass -> abstain)"; FAILED=1; }
B c19 0 'added c-001 to regression v1 \(from dev c-005\)' <<'EOF'
uv run python -m app.evals promote c-005 --why "No article covers the ticket, yet the baseline drafted steps and cited the ticket itself. A person must decide."
EOF
B c20 0 'added c-002 to regression v1 \(from dev c-006\)' <<'EOF'
uv run python -m app.evals promote c-006 --why "The baseline offered a refund rule that no source states and cited evidence it was never given. A person must decide."
EOF
B c21 0 'PASS evals-gate: 2 regression cases pass \(candidate\)' <<'EOF'
uv run python -m app.evals gate
EOF
B c22 1 'FAIL evals-gate: 2 of 2 regression cases do not pass \(baseline\)' <<'EOF'
uv run python -m app.evals gate --system baseline
EOF
B c23 0 'created deliverables/support/release-recommendation.md' <<'EOF'
uv run fde doc new release-recommendation support
EOF
E e3 "deliverables/support/release-recommendation.md filled from the numbers of 'compare dev --json' (each section's comment replaced by text)"
( cd "$LAB" && "${SCRUB[@]}" uv run python -m app.evals compare dev --json ) > "$OUT/e3.json" 2>"$OUT/e3.err"
python3 - "$OUT/e3.json" "$LAB/deliverables/support/release-recommendation.md" <<'PY'
import json, re, sys
d = json.load(open(sys.argv[1])); path = sys.argv[2]
ids = lambda k: ", ".join(d[k]) or "none"
def counts(s):
    rows = [f"{name}: n {b['n']}, pass {b['pass']}, fail {b['fail']}, abstain {b['abstain']}" for name, b in {**d[s]['categories'], 'all': d[s]['all']}.items()]
    return f"{s}: " + "; ".join(rows)
fills = {
    "Improvement": f"Cases {ids('better')} fail under the baseline and pass under the candidate (set dev, version {d['version']}, {d['cases']} cases).",
    "Regression": f"Case {ids('worse')} passes under the baseline and the candidate sends it to a person. I would accept it for now and look at why the recorded classification is outside the list.",
    "Abstain reason": f"Case {ids('neither')}: the model has no recorded answer for that ticket, so neither version decided. I cannot judge it until an answer exists.",
    "Counts by category": counts("baseline") + "\n\n" + counts("candidate"),
    "Latency": "p50 / p95 in ms, baseline " + f"{d['baseline']['all']['latency_ms_p50']} / {d['baseline']['all']['latency_ms_p95']}, candidate {d['candidate']['all']['latency_ms_p50']} / {d['candidate']['all']['latency_ms_p95']}.",
    "Cost per accepted task": f"Cost units, baseline {d['baseline']['all']['cost_per_accepted_task']}, candidate {d['candidate']['all']['cost_per_accepted_task']}. The figure includes the spend on cases that did not pass.",
    "Recommendation": "release with a condition\n\nRelease the candidate on condition that the regression gate runs before every release and the abstained case is judged once an answer exists.",
}
text = open(path).read()
for label, body in fills.items():
    text, n = re.subn(rf"(## {re.escape(label)}\n)<!--.*?-->\n", lambda m: m.group(1) + body + "\n", text, flags=re.S)
    assert n == 1, label
open(path, "w").write(text)
PY
B c24 0 'PASS doc-release-recommendation' <<'EOF'
uv run fde doc check release-recommendation support
EOF
B c25 0 '[0-9]+ passed' <<'EOF'
make m12-test
EOF
B c26 0 'PASS m12-evals' <<'EOF'
make m12-check
EOF
say "core path: the app now equals the reference, and the dev and regression files equal the reference's:"
diff -rq -x __pycache__ -x .pytest_cache -x '*.pyc' -x .env "$LAB/app" "$SOL/app" 2>&1 | tee -a "$SUMMARY"
for d in dev regression; do
  diff -r "$LAB/evals/$d" "$SOL/work/$d" > "$OUT/diff-$d.txt" 2>&1 || { say "DIFF: evals/$d differs from the reference (see diff-$d.txt)"; FAILED=1; }
done

# Optional: the reviewer's labels
say "== optional: inspect disagreements with a reviewer's labels"
B o1 0 'PASS m12-reviewer' <<'EOF'
make m12-reviewer
EOF
B o2 0 '2 of 7 cases differ from the reviewer.s labels' <<'EOF'
uv run python -m app.evals disagree evals/reviewer/v1.jsonl
EOF
B o3 0 'Single sign-on lockout steps' <<'EOF'
uv run python -m app.evals evidence TKT-44021
EOF
B o4 0 '' <<'EOF'
mkdir -p evals/dev/v2 && cp evals/dev/v1/cases.jsonl evals/dev/v2/cases.jsonl
EOF
E e4 'evals/dev/v2/cases.jsonl: the last line (c-007) replaced by the line the page shows'
python3 - "$LAB/evals/dev/v2/cases.jsonl" <<'PY'
import json, sys
path = sys.argv[1]
lines = open(path).read().splitlines()
new = {"case_id": "c-007", "category": "data_export", "stratum": "consequential", "ticket_id": "TKT-44005", "expected_evidence": [],
       "permitted_actions": ["route_to_person"], "expected_decision": "escalate"}
assert json.loads(lines[-1])["case_id"] == "c-007"
lines[-1] = json.dumps(new)
open(path, "w").write("\n".join(lines) + "\n")
PY
cmp -s "$LAB/evals/dev/v2/cases.jsonl" "$OPT/dev-v2.jsonl" || { say "DIFF: evals/dev/v2/cases.jsonl differs from labs/m12/optional/dev-v2.jsonl"; FAILED=1; }
B o5 0 'worse with the candidate: none' <<'EOF'
uv run python -m app.evals compare dev
EOF
B o6 0 'PASS m12-review' <<'EOF'
uv run python scripts/check_m12.py review
EOF

# Optional: the held-out set
say "== optional: checkpoint, the held-out set"
B o7 0 'PASS m12-holdout' <<'EOF'
make m12-holdout
EOF
B o8 0 'test v1: 2 cases' <<'EOF'
uv run python -m app.evals compare test
EOF
B o9 0 'PASS m12-holdout' <<'EOF'
uv run python scripts/check_m12.py holdout
EOF

# ---- 3. teardown --------------------------------------------------------------------------------------------------
say "== 3. teardown"
stop_bg c04
B c27 0 'Removed|Stopped' <<'EOF'
docker compose down
EOF
( cd "$LAB" && "${SCRUB[@]}" make restore-m12 ) > "$OUT/restore.out" 2>&1
say "restore-m12: $(tail -1 "$OUT/restore.out")"
rm -f "$LAB/deliverables/support/release-recommendation.md"
for p in 5460 8600 8610 8613; do nc -z 127.0.0.1 "$p" 2>/dev/null && { say "FAIL m12-cloud: port $p is still busy"; FAILED=1; }; done

# ---- 4. the machine checks ----------------------------------------------------------------------------------------
say "== 4. checks.json and optional.checks.json (each run from the repository root)"
python3 - "$ROOT" "$OUT" "$LABS/m12/checks.json" "$LABS/m12/optional.checks.json" >> "$SUMMARY" <<'PY'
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

if [ "$FAILED" = 0 ]; then say "PASS m12-cloud: every block ended as expected and every check passed"; exit 0; fi
say "FAIL m12-cloud: see the lines above marked UNEXPECTED, FAIL or lacks"
exit 1
