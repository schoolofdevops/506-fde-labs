#!/bin/sh
# The release gate, the way a CI job calls it: one command, exit 0 only when every check passes.
#   sh release/ci.sh            run the gate for the code in app/ and evals/
#   sh release/ci.sh --clean    copy the code to a new folder first, check the fingerprint there and run the tests and the evaluation there
# Needs the database (5460), the sandbox ticketing API (8610), the model endpoint (8613) and, for the controls, the page (8600).
# Nothing here needs an account or a key: a hosted CI service only has to start the same services and call this file.
cd "$(dirname "$0")/.." || exit 2
if [ "${1:-}" = "--clean" ]; then
  exec uv run python -m app.release golive
fi
exec uv run python -m app.release gate
