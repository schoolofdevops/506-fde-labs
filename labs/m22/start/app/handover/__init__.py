"""The handover (module 21): a runbook the customer's administrator can run, a reverse demo that proves it, who owns what, and the pack.

rules.py       can this role run this runbook step as written? (you write it, test first)
runbook.py     reads deliverables/support/runbook.md into steps
perms.py       which role may run which command, and the narrow grants that add one exact command for one person
drill.py       the reverse demo: runs every step as the administrator and says what failed
ownership.py   the ownership table (deliverables/support/ownership.toml) and what is wrong with it
pack.py        the handover pack: what exists, what is missing
access.py      revoking and restoring a person's access
__main__.py    the command line: uv run python -m app.handover --help
"""
