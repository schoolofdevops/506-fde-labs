"""Read tools and the one write action (module 11).

tools.py      the read tools and the check on every tool request
lookup.py     the fixed workflow and the loop that lets a model choose the next lookup
approvals.py  asking for an approval, giving one, and the rule that decides whether it covers a request
note.py       the action add_note: check, look for a replay, check the approval, write, record
audit.py      one row per attempt
service.py    the calls every interface uses (the REST routes in api.py, an MCP server, the command line)
"""
