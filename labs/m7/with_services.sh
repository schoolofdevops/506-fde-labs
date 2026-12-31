#!/usr/bin/env bash
# Run one command (from labs/fde-lab/) while the sandbox ticketing API and the inherited app are running.
# Usage: labs/m7/with_services.sh uv run python scripts/trace_ticket.py TKT-48213
# Exit 2 (SKIP) when a port is taken or the services do not start.
. "$(dirname "$0")/services.sh"
start_services || exit 2
trap stop_services EXIT
cd "$lab" && "$@"
