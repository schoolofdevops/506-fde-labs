# release/

The CI script and an example of how a hosted CI service would call it (module 15).

- `ci.sh` runs the release gate. Exit 0 only when every check passes. `sh release/ci.sh --clean` copies the code to a new folder first.
- `ci.yml` is an example workflow for a hosted CI service. It is not required and the course does not run it.

The gate itself is `uv run python -m app.release gate`; these files only call it.
