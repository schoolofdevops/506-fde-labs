"""Pilot adoption (module 18): why do analysts bypass the assist, and what is the smallest change worth testing?

rules.py       the rule that sorts one ticket session: used, trust, placement or not_eligible (you write it, test first)
layout.py      the order of the four blocks on the ticket page, and what a replay can say about it (pure)
report.py      the counts, the sorted sessions, the fingerprint table and the replay, as pure functions plus their tables
store.py       the recorded observation (sessions.json) and the table app.session_events
__main__.py    the command line: uv run python -m app.adoption --help
"""
