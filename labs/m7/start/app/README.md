# Support ticket page

A small web page that shows one support ticket and its history. It reads the ticket from the customer's
ticketing system and writes a log line for every request.

Written for the support team's pilot. Ask the team if anything here is unclear.

## Run it

    pip install -r requirements.txt
    export TICKETING_URL=http://localhost:8610
    uvicorn app.main:app --port 8600

Then open http://localhost:8600/ticket/TKT-48213

## Settings

| Name | What it is |
|---|---|
| `TICKETING_URL` | Address of the ticketing API |
| `TICKETING_API_TOKEN` | The token the ticketing API wants in the `Authorization` header |
| `LOG_DIR` | Folder for the log file, default `logs/` (the file is `app.log`) |

## Who is calling

The page reads the caller from the `X-User` header. If it is missing, the page assumes an analyst.

## Tests

    pytest app/tests

## Layout

    app/main.py        the web page
    app/settings.py    settings
    app/clients/       code that calls other systems
    app/templates/     the HTML
