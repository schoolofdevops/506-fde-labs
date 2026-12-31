"""The evidence behind a ticket (module 9): three lookups with fixed rules, no model.

    store.py    reads and writes the app's own tables (entitlements, documents, notes, usage events)
    lookup.py   which help articles go with a ticket
    rules.py    what a customer's plan allows
    items.py    puts the three sources together as evidence items for the page
    seed.py     the synthetic plans and articles

    uv run python -m app.evidence migrate   create the tables and load the synthetic plans and articles
"""
