"""The ticket connector (module 8): copies tickets from the ticketing system into the app's own tables.

    uv run python -m app.connector sync        read the tickets and store them
    uv run python -m app.connector report      the report of the last run
    uv run python -m app.connector quarantine  the records held back, and why

source.py reads (pages, retries). rules.py decides what is ambiguous. store.py writes (upsert).
sync.py runs the steps and builds the report. All data is synthetic.
"""
