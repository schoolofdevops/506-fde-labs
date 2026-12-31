"""Authorization (module 14): who may read or write what, decided in code before anything is fetched.

rules.py     the three rules, as pure functions (you write them in the lab)
tenants.py   which tenant a customer belongs to
data.py      the list of revoked users, in the table app.revocations
gate.py      asks the rules before the page, the REST routes and the command line read or write for a caller
probe.py     sends the same ten requests as different callers and says which were handled as required
injection.py runs a small set of recorded model answers, written under a planted instruction in an article, through the drafting path
trace.py     (optional section) a log of one request with every field the reviewer does not need removed

Identity is synthetic in this course: the caller says who they are in two headers and the app trusts them (see identity.py).
This module adds authorization on top of that. It does not add sign-in.
Run:  uv run python -m app.authz migrate | probe | injection | audit [ticket id] | trace <request id>
"""
