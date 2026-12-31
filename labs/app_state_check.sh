#!/usr/bin/env bash
# The app in labs/fde-lab/app must be the untouched starting files of one module.
# Each module leaves it that way after its checks. A later module's starting files also count.
# Usage: labs/app_state_check.sh    (run from the repository root)
here="$(cd "$(dirname "$0")" && pwd)"
for start in "$here"/m*/start/app; do
  [ -d "$start" ] || continue
  if diff -rq -x __pycache__ -x '*.pyc' -x .pytest_cache -x .env "$start" "$here/fde-lab/app" >/dev/null 2>&1; then
    echo "PASS app-state: SAME-AS-START ($(basename "$(dirname "$(dirname "$start")")"))"
    exit 0
  fi
done
echo "FAIL app-state: labs/fde-lab/app does not match any module's starting files"
exit 1
