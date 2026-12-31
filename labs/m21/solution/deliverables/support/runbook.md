# Runbook: running the support assistant at Corvane

<!-- This is the runbook as the vendor wrote it before the handover. Run it with: uv run python -m app.handover drill
     The drill reads each step under "## Steps" and runs the line after "run:" as written. -->

## Owner

kenji

## Steps

### Step 1. Start the page and check it answers

- topic: health
- run: uv run python -m app.incident status
- expect: page /health
- if it fails: start the page again with `uv run uvicorn app.main:app --port 8600`, then run this step again.

### Step 2. Refresh the ticket source

- topic: refresh
- run: uv run python -m app.connector sync
- expect: numbers add up: yes
- if it fails: read the line after "SKIP connector"; if the ticketing system answers 429, wait and run it again, then go to step 4.

### Step 3. Read the report

- topic: report
- run: uv run python -m app.observe report
- expect: Measures from the spans
- if it fails: the page has served no requests yet; open one ticket and run this step again.

### Step 4. Inspect errors

- topic: errors
- run: uv run python -m app.incident status
- expect: 429 (rate limited)
- if it fails: if the list read answers 200 and the oldest saved copy is inside its limit, there is no error to fix.

### Step 5. Recover from a rate limit

- topic: recover
- run: uv run python -m app.incident recover
- expect: recovered
- if it fails: run it once more; if the table still says no, call the second person under Escalation routes.

### Step 6. See what analysts are shown

- topic: pages
- run: uv run python -m app.release status
- expect: generation switch
- if it fails: check the database is running, then run it again.

### Step 7. Switch generation off

- topic: switch-off
- run: uv run python -m app.ai switch GENERATION_ENABLED off
- expect: GENERATION_ENABLED is now off
- if it fails: check the database is running; the page reads the switch on its next request.

### Step 8. Switch generation on

- topic: switch-on
- run: uv run python -m app.ai switch GENERATION_ENABLED on
- expect: GENERATION_ENABLED is now on
- if it fails: check the database is running.

### Step 9. Revoke someone's access

- topic: revoke
- run: uv run python -m app.handover revoke joel --reason "left the team"
- expect: revoked: joel
- if it fails: only an administrator or a security reviewer can do this; check who you are running as.

### Step 10. Read the adoption funnel

- topic: funnel
- run: uv run python -m app.metrics funnel
- expect: Adoption, from what the application recorded
- if it fails: nothing has been recorded yet; ask the vendor to load the observation.

### Step 11. Roll back the release

- topic: rollback
- run: uv run python -m app.release rollback --reason "reverse demo"
- expect: rolled back: stage
- if it fails: check the database is running. A rollback puts the release back to the evidence panel only and switches generation off; turn it on again (step 8) only when Anjali agrees.

## Escalation routes

First, Kenji (IT administrator) through the support-tools chat channel, then the IT desk line. If Kenji cannot be reached in 30 minutes, Anjali (VP of support). For a defect in the assistant itself, such as a wrong draft or a model that stops answering, the Quillstone engagement channel, which answers on working days.

## Unresolved risks

- Roles are fixed in the application's code, so a change of role needs a change by the vendor. Owner: Kenji.
- There is no screen for the revocation list: it is changed from the command line. Owner: Kenji.
- The model endpoint is a recording in this engagement; a live endpoint has not been tried. Owner: Farah.

## Review date

2027-01-29
