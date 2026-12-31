#!/usr/bin/env bash
# Module 24 end-to-end run on a fresh Linux VM, with no interaction and no secrets.
#
# What it does, in order (all from the module 24 starting files):
#   1. starter checks         run_check.sh start core   (the documented failures are expected)
#   2. the learner path       every command of the lab page in order, under its block id (c01..c16, e1..e4, o1..o4, e5, e6),
#                             applying the reference files one edit at a time where the page asks for an edit
#   3. teardown               make restore-m24 (removes case-study/ and case-study-clone/)
#   4. the machine checks     every entry of labs/m24/checks.json and labs/m24/optional.checks.json
#
# Needs: bash, python3 (3.8 or newer for reproduce.py, 3.12 for the lab), git, uv, make, nc. Module 24 starts NO service: no docker, no database,
# no ERP, no network. Sends no secrets: every command runs as  env -i HOME PATH TERM=dumb LANG=C.UTF-8.
# Run it after the module 23 run on the same VM is finished: module 24 starts from the module 23 solution tree and fills any missing module 23
# file from the module 23 reference (make restore-m24).
#
# Usage (from any folder, with a copy of the repository's labs/ tree next to it):
#     labs/m24/tools/cloud_run.sh [OUTPUT_DIR]          default OUTPUT_DIR: ./m24-cloud-out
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
REF="$LABS/m24/solution/case-study"
CS="$LAB/case-study"
OUT="$(mkdir -p "${1:-./m24-cloud-out}" && cd "${1:-./m24-cloud-out}" && pwd)"
SUMMARY="$OUT/summary.txt"
FAILED=0

: > "$SUMMARY"
say() { echo "$*" | tee -a "$SUMMARY"; }

# ---- the scrubbed environment ----------------------------------------------------------------------------------
SCRUB=(env -i HOME="$HOME" PATH="$PATH" TERM=dumb LANG=C.UTF-8)

# ---- preflight ---------------------------------------------------------------------------------------------------
for t in bash python3 git uv make nc; do
  command -v "$t" >/dev/null 2>&1 || { say "SKIP m24-cloud: $t is not installed"; exit 2; }
done
[ -d "$LAB/app" ] && [ -d "$LABS/m24/solution/app" ] && [ -d "$LABS/m23/solution/deliverables" ] || { say "SKIP m24-cloud: run this from a copy of the repository that has labs/fde-lab, labs/m23 and labs/m24"; exit 2; }
say "m24 cloud run, $(date -u +%Y-%m-%dT%H:%M:%SZ), $(uname -sm), git $(git --version | cut -d' ' -f3), uv $(uv --version | cut -d' ' -f2), python3 $(python3 --version | cut -d' ' -f2), lab python $("${SCRUB[@]}" bash -c "cd '$LAB' && uv run python --version" 2>/dev/null | cut -d' ' -f2)"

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
( cd "$ROOT" && "$LABS/m24/run_check.sh" start core ) > "$OUT/start-core.out" 2>&1
rc=$?; echo "$rc" > "$OUT/start-core.exit"; echo "labs/m24/run_check.sh start core" > "$OUT/start-core.cmd"
want="FAIL m24-casestudy: not yet right: rules, repo, clone"
if [ "$rc" = 1 ] && grep -qF -- "$want" "$OUT/start-core.out"; then say "starter core: exit 1, as documented ($want)"
else say "starter core: UNEXPECTED exit $rc"; tail -3 "$OUT/start-core.out" | tee -a "$SUMMARY"; FAILED=1; fi

# ---- 2. the learner path -----------------------------------------------------------------------------------------
say "== 2. the learner path, from the starting files"
B c01 0 'PASS restore-m24' <<'EOF'
make restore-m24
EOF
B c02 0 'First, a repository that a stranger can clone' <<'EOF'
uv run fde message purchasing portfolio
EOF

# Part A: build the repository from the engagement's files
B c03 0 'PASS casestudy-sources: 3 files to take, 1 optional not there, 0 refused' <<'EOF'
uv run python -m app.casestudy sources
EOF
B c04 0 'PASS casestudy-build: 12 files written to case-study/' <<'EOF'
uv run python -m app.casestudy build
EOF
B c05 1 'FAIL casestudy-check: 2 of 8 rules not met' <<'EOF'
uv run python -m app.casestudy check
EOF

# Part B: the decision log and the labelled outcomes
E e1 "case-study/decisions.md replaced by labs/m24/solution/case-study/decisions.md (the four reasons)"
cp "$REF/decisions.md" "$CS/decisions.md"
E e2 "case-study/README.md: Background names Northfield Foods Ltd, Outcomes says 'Stockouts fell by 53% and rush orders by half.', Limits says 'None.' (the first draft)"
python3 - "$CS/README.md" <<'PY'
import re, sys
f = sys.argv[1]
t = open(f, encoding="utf-8").read()
new = {"Background": "I reused the reader of the Corvane connector, and a similar request I handled for Northfield Foods Ltd last year.",
       "Outcomes": "Stockouts fell by 53% and rush orders by half.", "Limits": "None."}
for h, s in new.items():
    t = re.sub(rf"(^## {h}\n)(.*?)(?=^## |\Z)", lambda m: m.group(1) + s + "\n\n", t, flags=re.M | re.S)
open(f, "w", encoding="utf-8").write(t)
PY
B c06 1 'FAIL casestudy-check: 3 of 8 rules not met' <<'EOF'
uv run python -m app.casestudy check
EOF
E e3 "case-study/README.md replaced by labs/m24/solution/case-study/README.md (the version that passes)"
cp "$REF/README.md" "$CS/README.md"
B c07 0 'PASS casestudy-check: 8 of 8 rules met' <<'EOF'
uv run python -m app.casestudy check
EOF

# Part C: prove it reproduces from a clean clone
B c08 0 '' <<'EOF'
git -C case-study init -q -b main && git -C case-study config user.name "Your Name" && git -C case-study config user.email "you@example.test"
EOF
B c09 0 '' <<'EOF'
git -C case-study add README.md decisions.md outcomes.csv assumptions.json reproduce.py .gitignore evidence && git -C case-study commit -q -m "Case study: Marlow Pumps purchasing (synthetic)"
EOF
B c10 0 '' <<'EOF'
git clone -q case-study case-study-clone
EOF
B c11 1 'data/warehouse_counts.csv is not in this clone' <<'EOF'
(cd case-study-clone && python3 reproduce.py)
EOF
B c12 0 'data/' <<'EOF'
git -C case-study check-ignore -v data/warehouse_counts.csv
EOF
E e4 "case-study/.gitignore replaced by labs/m24/solution/case-study/.gitignore (the data/ lines removed)"
cp "$REF/.gitignore" "$CS/.gitignore"
B c13 0 '' <<'EOF'
git -C case-study add .gitignore data && git -C case-study commit -q -m "Track the data files"
EOF
B c14 0 '' <<'EOF'
rm -rf case-study-clone && git clone -q case-study case-study-clone
EOF
B c15 0 'PASS reproduce' <<'EOF'
(cd case-study-clone && python3 reproduce.py)
EOF

# Part D: the check
B c16 0 'PASS m24-casestudy' <<'EOF'
make m24-check
EOF
diff -rq -x __pycache__ -x .pytest_cache -x '*.pyc' -x .env "$LAB/app" "$LABS/m24/solution/app" 2>&1 | tee -a "$SUMMARY"

# Optional: the demo and the stories
say "== optional: the demo and the stories"
B o1 0 'created case-study/demo.md' <<'EOF'
uv run python -m app.casestudy demo --init
EOF
E e5 "case-study/demo.md replaced by labs/m24/solution/case-study/demo.md (the five parts written)"
cp "$REF/demo.md" "$CS/demo.md"
B o2 0 'PASS casestudy-demo: 5 of 5 rules met' <<'EOF'
uv run python -m app.casestudy demo
EOF
B o3 0 'created case-study/stories.md' <<'EOF'
uv run python -m app.casestudy stories --init
EOF
E e6 "case-study/stories.md replaced by labs/m24/solution/case-study/stories.md (the three stories written)"
cp "$REF/stories.md" "$CS/stories.md"
B o4 0 'PASS casestudy-stories: 8 of 8 rules met' <<'EOF'
uv run python -m app.casestudy stories
EOF

# ---- 3. teardown (not on the page: the proof run leaves nothing behind) --------------------------------------------
say "== 3. teardown"
( cd "$LAB" && "${SCRUB[@]}" make restore-m24 ) > "$OUT/restore.out" 2>&1
say "restore-m24: $(tail -1 "$OUT/restore.out")"
for p in 5460 8600 8610 8611 8612 8613; do nc -z 127.0.0.1 "$p" 2>/dev/null && { say "FAIL m24-cloud: port $p is busy (module 24 starts nothing: another run left it)"; FAILED=1; }; done

# ---- 4. the machine checks ----------------------------------------------------------------------------------------
say "== 4. checks.json and optional.checks.json (each run from the repository root)"
python3 - "$ROOT" "$OUT" "$LABS/m24/checks.json" "$LABS/m24/optional.checks.json" >> "$SUMMARY" <<'PY'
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

if [ "$FAILED" = 0 ]; then say "PASS m24-cloud: every block ended as expected and every check passed"; exit 0; fi
say "FAIL m24-cloud: see the lines above marked UNEXPECTED, FAIL or lacks"
exit 1
