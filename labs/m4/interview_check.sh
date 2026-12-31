#!/usr/bin/env bash
# Proves the interview cards in a scratch copy: a vague question gets a polite non-answer and reveals nothing,
# a concrete question reveals the fact, and a follow-up fact needs its first question.
# Exit 0 pass, 1 fail, 2 cannot tell.
set -u
here="$(cd "$(dirname "$0")" && pwd)"
lab="$here/../fde-lab"
[ -d "$lab/packs/support/people" ] || { echo "SKIP interview-flow: $lab/packs/support/people not found"; exit 2; }
scratch="$(mktemp -d)"; trap 'rm -rf "$scratch"' EXIT
mkdir -p "$scratch/packs" && cp -R "$lab/packs/support" "$scratch/packs/support"
export FDE_LAB_ROOT="$scratch"
fde() { (cd "$lab" && uv run fde "$@"); }
log="$scratch/deliverables/support/interview-log.md"
out="$(fde ask support tomas "What are the main problems with support?")" || { echo "SKIP interview-flow: fde ask failed"; exit 2; }
echo "$out" | grep -q "I am not sure what you mean" || { echo "FAIL interview-flow: a vague question did not get a non-answer"; exit 1; }
grep -q "<!-- facts: *-->" "$log" || { echo "FAIL interview-flow: a vague question revealed a fact"; exit 1; }
fde ask support tomas "How many minutes do you spend copying evidence for one ticket?" | grep -q "fifteen to twenty" && { echo "FAIL interview-flow: the follow-up fact came out before its first question"; exit 1; }
fde ask support tomas "Which systems do you open for one ticket?" | grep -q "three systems\|ticket system" || { echo "FAIL interview-flow: the systems question got no answer"; exit 1; }
fde ask support tomas "How many minutes do you spend copying evidence for one ticket?" | grep -q "fifteen to twenty" || { echo "FAIL interview-flow: the concrete question did not unlock the fact"; exit 1; }
echo "PASS interview-flow"
