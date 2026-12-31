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
| `TRACE_FILE` | Where spans are written (module 16), default `var/traces.jsonl`; `off` turns tracing off |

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

## The model (module 10)

The page suggests a category and a draft reply. One file, `app/ai/adapter.py`, calls the model endpoint. In the lab
the endpoint on port 8613 answers from recordings. Every answer is checked in `app/ai/schema.py` before the page
uses it, and `app/ai/policy.py` holds the rules a model cannot overrule.

| Name | What it is |
|---|---|
| `MODEL_BASE_URL` | Address of the model endpoint, default `http://127.0.0.1:8613/v1` |
| `MODEL_API_KEY` | The key the endpoint wants; the lab value is a placeholder |
| `MODEL_NAME` | The model to ask for, default `recorded` |
| `GENERATION_ENABLED` | `off` leaves the page with the evidence panel only |
| `EXTERNAL_MODEL_CALLS` | `off` means nothing is sent to a model endpoint |

Both switches can also be turned off while the app runs: `uv run python -m app.ai switch GENERATION_ENABLED off`.

## Tools and the note action (module 11)

`app/actions/` holds the read tools, the comparison of a fixed workflow with a model that chooses its lookups, and the
one action that writes: a note in the ticketing sandbox. `app/actions/service.py` is the only way in. The REST routes
under `/api` (`app/actions/api.py`), the command line (`uv run python -m app.actions`) and an MCP server all call it.

| Rule | Where |
|---|---|
| Which tool requests are allowed | `app/actions/tools.py`, `check_call` |
| How many lookups a model may ask for | `app/actions/lookup.py`, `MAX_STEPS` |
| Whether an approval covers a request | `app/actions/approvals.py`, `check` |
| What happens when a request is sent twice | `app/actions/note.py`, `previous` |

| Name | What it is |
|---|---|
| `APPROVAL_TTL_SECONDS` | Seconds an approval can be used after it is asked for, default `900` |
| `STALE_COPY_LIMIT_MINUTES` | A draft is offered only from a saved copy at most this old, default `60`; `off` turns the check off (module 17) |
| `HEALTH_CHECKS_DATA` | `on` makes `/health` also report the age of the oldest saved copy, default `off` (module 17) |

Identity is synthetic: the REST routes trust the `X-Lab-User` header and the MCP server trusts `LAB_USER`.

## Pilot adoption (module 18)

`app/adoption/` holds a recorded observation of three analysts working the same seven tickets, the rule that sorts a ticket session (`rules.py`, written in the lab), the report and replay over the stored sessions, and the order of the blocks on the ticket page (`layout.py`). Run it with `uv run python -m app.adoption --help`.

| Name | What it is |
|---|---|
| `ASSIST_PLACEMENT` | `after_note` (the assist below the note box, as before) or `before_note` (above it), default `after_note` (module 18) |

## Adoption and outcome metrics (module 19)

`app/metrics/` turns what the application recorded into an adoption funnel with its denominators (`report.py`), prints every rate with its two counts and no percentage under 10 cases (`rates.py`, written in the lab), and compares shown against not shown on eligible cases like with like. The comparison reads seeded practice data (`practice_cases.csv`, made for the lab, not a customer's cases). Run it with `uv run python -m app.metrics --help`.

## The business case (module 20)

`app/economics/` reads an assumptions file (`deliverables/support/assumptions.toml`, started with `uv run python -m app.economics init`) and prints one month of the assist at a low, an expected and a high value: attempts, accepted drafts, hours released, the value of those hours (capacity, not cash), the recurring cost, the cost per successful task (`rules.py`, written in the lab), the cash view, the break-even and the recommendation the numbers support. Beside the assumptions it prints what the application recorded and what the practice weeks hold, each labelled. All money is in Indian rupees (INR), synthetic, and rounded half up from exact values (`money.py`). Run it with `uv run python -m app.economics --help`.

## The handover (module 21)

`app/handover/` makes the runbook something the customer's administrator can run. `uv run python -m app.handover drill` plays the administrator (Kenji, role `admin`): it reads `deliverables/support/runbook.md`, runs each step exactly as written with his permissions, and prints PASS or the reason a step cannot be run (`rules.py`, written in the lab: a command that does not exist, a command for another role, a path on another machine). `owners` prints who owns each alert, switch and recurring job and fails while an owner or backup is a Quillstone person. `pack` writes the handover pack: an index of what exists and what is missing. `revoke` and `restore` change who has access (the table of module 14). Run it with `uv run python -m app.handover --help`.

## Reusing the connector (module 22)

`app/reuse/` shows what in the connector is reusable. A profile (`deliverables/support/profiles/<name>.toml`, 26 settings: how to ask the source, how patient to be, what a record is called) holds the facts about one source. `mapping.py` (`map_record`, written in the lab) turns a record of any source into one canonical record using its profile. `reader.py` reads every page with the connector's own page walk and retry, with the question and the retry numbers taken from the profile, and counts what it read. `inventory` prints what is shared code, what is profile and what could not be generalised; `evidence` counts how often each friction occurred in what the application recorded. The connector in `app/connector/` is unchanged. Run it with `uv run python -m app.reuse --help`.

## The independent engagement (module 23)

`app/practical/` supports the second customer, Marlow Pumps, a pump manufacturer (customer pack three, `packs/purchasing/`). It reads the practice ERP (port 8612, read-only) over HTTP, reads the ERP's purchase orders with the reader of module 22 through a third profile (`deliverables/purchasing/profiles/erp.toml`), counts which fields of an ERP record do not reach the canonical record, counts the baselines of two measures, and checks two files you write: the acceptance test (`accept.py`, eight rules, each with a reason that never gives the answer) and the twelve-hour plan (`plan.py`, five rules). Nothing is stored and nothing is bought. Run it with `uv run python -m app.practical --help`.

## The public case study (module 24)

`app/casestudy/` turns the engagement of module 23 into a repository a stranger can clone and rerun, with no service and no network. `sources` lists the four files of `deliverables/purchasing/` the builder may take and refuses a secret by name; `build` writes `case-study/` (a README, a decision log, two simulated outcomes counted from the seeded data of the practice ERP, the evidence files, the data and `reproduce.py`); `check` applies eight rules (`rules.py`: the files, the story, the decisions, the labels, the names, the secrets, the paths and the figures) and says what is missing without giving the answer. The optional `demo` and `stories` check a three-minute script and three stories (`story.py`). Every name, part and figure is synthetic, and every "after" figure is simulated: counted figures with one assumption applied. Run it with `uv run python -m app.casestudy --help`.

## Interview practice and the first 90 days (module 25)

`app/exercise/` is the timed integration exercise: `orders.py` reads the purchase-order answer of the practice ERP into `Order` records, and `answer.py` builds that answer in two versions from the seeded data (version 2 writes the field `expedited` as the text "Y" or "N"). Run it with `uv run python -m app.exercise --help`. `app/interview/` keeps the clock of the exercise (`timer.py`: a start and a stop from your own run, the time shown and never judged) and applies rules to what you write: your explanation of the failing test (`explain.py`, five rules read against the real cause), your 30/60/90-day plan (`plan.py`, five rules), and in the optional sections the discovery role-play (`roleplay.py`) and the system design review (`design.py`). The rules say what is missing and never write the answer, and none of them can see whether an assistant helped you. Run it with `uv run python -m app.interview --help`. Every name, part and figure is synthetic.
