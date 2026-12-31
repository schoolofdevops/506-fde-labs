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

## Tests

    uv run pytest app/tests

## Layout

    app/main.py        the web page and its routes
    app/settings.py    settings
    app/identity.py    who is calling
    app/logs.py        the JSON log
    app/clients/       code that calls other systems
    app/templates/     the HTML
