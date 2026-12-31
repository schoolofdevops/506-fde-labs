#!/usr/bin/env bash
# Run the module 24 check against a scratch copy of the starting files or the reference files. Nothing is started: module 24 needs no service.
# Never touches labs/fde-lab/app, your deliverables or your case-study/. The scratch copy of the starting files has the repository the builder writes and
# nothing you write (no reasons, no README sections, no git repository), so the starting run fails for exactly the reasons the lab shows; the scratch
# copy of the reference files has the reference ones and a git repository with the fixed .gitignore committed.
# Usage: labs/m24/run_check.sh <start|solution> <core|optional|refusals>
# Exit 0 pass, 1 fail, 2 cannot tell.
set -u
. "$(dirname "$0")/services.sh"
tree="${1:-solution}"; which="${2:-core}"
case "$tree" in start|solution) ;; *) echo "SKIP m24: first argument is start or solution"; exit 2;; esac
case "$which" in core|optional|refusals) ;; *) echo "SKIP m24: second argument is core, optional or refusals"; exit 2;; esac
scratch="$(mktemp -d)"
cleanup() { rm -rf "${scratch:?}"; }
trap cleanup EXIT
scrub() { env -i HOME="$HOME" PATH="$PATH" TERM=dumb LANG=C.UTF-8 GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_SYSTEM=/dev/null "$@"; }
mkdir -p "$scratch/packs"
cp -R "$here/$tree/app" "$scratch/app"
cp -R "$lab/packs/purchasing" "$scratch/packs/purchasing"
# the engagement of module 23 is the input of this module, not something this module's learner writes: the reference files stand in for it
cp -R "$here/../m23/solution/deliverables" "$scratch/deliverables"
# build the repository the way the lab does (no service), from the scratch folder
( cd "$scratch" && scrub env PYTHONPATH="$scratch:$lab" FDE_LAB_ROOT="$scratch" PYTHONDONTWRITEBYTECODE=1 uv run --project "$lab" python -m app.casestudy build >/dev/null ) \
  || { echo "SKIP m24: the builder failed in the scratch copy"; exit 2; }
# the files the learner writes: the reference ones for the solution tree and for the optional and refusals checks, none for the starting tree
if [ "$tree" = solution ] || [ "$which" != core ]; then
  for f in README.md decisions.md .gitignore demo.md stories.md; do cp "$here/solution/case-study/$f" "$scratch/case-study/$f"; done
fi
# a git repository with one commit: the reference repository for the solution tree (the fixed .gitignore is already in place)
if [ "$tree" = solution ] && [ "$which" != refusals ]; then
  ( cd "$scratch/case-study" && scrub git init -q -b main && scrub git add README.md decisions.md .gitignore demo.md stories.md outcomes.csv assumptions.json reproduce.py data evidence \
      && scrub git -c user.name="Reference Author" -c user.email="author@example.test" commit -q -m "Case study: Marlow Pumps purchasing (synthetic)" ) \
    || { echo "SKIP m24: git failed in the scratch copy"; exit 2; }
fi
cd "$lab" && scrub uv run python scripts/check_m24.py "$which" --root "$scratch"
