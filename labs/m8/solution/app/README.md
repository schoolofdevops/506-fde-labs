# Support ticket page

A small web page that shows one support ticket and its history. It reads the ticket from the customer's
ticketing system and writes a log line for every request.

Written for the support team's pilot. Ask the team if anything here is unclear.

## Run it

Run these from the root of the lab repository (the folder that holds `app/`), with `uv`:

    cp app/.env.example app/.env
    uv run uvicorn app.main:app --port 8600

Then open http://localhost:8600/tickets/TKT-48213

The ticketing API must be running first (the sandbox is on port 8610).

## Settings

Each setting is an environment variable. `app/.env` fills in any the environment leaves out.
`app/.env.example` lists them all.

| Name | What it is |
|---|---|
| `TICKETING_BASE_URL` | Address of the ticketing API |
| `TICKETING_API_TOKEN` | The token the ticketing API wants in the `Authorization` header |
| `REQUEST_TIMEOUT_SECONDS` | How long to wait for the ticketing API, default 5 |
| `APP_LOG_FILE` | The log file, default `var/app.log` |

## Who is calling

The page reads the caller from two headers, `X-Lab-User` and `X-Lab-Tenant`, in `app/identity.py` and nowhere
else. If they are missing, the page assumes the analyst `tomas`. There is no sign-in: the headers are trusted as given.

## Logs

One JSON line per event, in the terminal and in `var/app.log`. Every line carries the `X-Correlation-ID` of the
request. The ID is passed on to the ticketing API, which logs it too.

## Connector (module 8)

Copies tickets from the ticketing system into the app's own tables in the database schema `app`
(`synced_tickets`, `sync_state`, `sync_runs`, `sync_quarantine`). Run it from `labs/fde-lab/`:

    make db-up && make m8-migrate
    uv run python -m app.connector sync            # incremental: starts at the saved position
    uv run python -m app.connector sync --full     # every ticket again
    uv run python -m app.connector report          # the report of the last run
    uv run python -m app.connector quarantine      # records held back, and why

Limits (page size, retries, waits) are in `app/settings.py`. The database address is `APP_DB_DSN`
(default in `settings.py`: the lab database on port 5460, synthetic data).

## Tests

    uv run pytest app/tests

## Layout

    app/main.py        the web page and its routes
    app/settings.py    settings
    app/identity.py    who is calling
    app/logs.py        the JSON log
    app/clients/       code that calls other systems
    app/connector/     the ticket connector: source.py (read), rules.py (check), store.py (write), sync.py (run)
    app/templates/     the HTML
