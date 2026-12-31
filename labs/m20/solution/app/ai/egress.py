"""What a call to a model must pass before it leaves the application.

Two questions are asked before every call, in this order:

1. Is the switch on?    EXTERNAL_MODEL_CALLS off means nothing is sent to any model endpoint, whoever asks.
2. May the data go there?  The host of the endpoint must be on the list the customer approved (MODEL_ALLOWED_HOSTS,
                           default: this machine only).

`decide` answers both. `Egress` is what `ModelClient` asks: it reads the switches fresh for every call and, when it
cannot read them, says no. A guard that fails open is not a guard.
"""
from __future__ import annotations

from urllib.parse import urlsplit

from ..connector import store as ticket_store
from ..settings import Settings
from . import switches
from .switches import Switches

BLOCKED = "blocked: "  # every refusal starts with this, so a caller can tell "not allowed" from "not answering"


def decide(sw: Switches, base_url: str, allowed_hosts: tuple[str, ...]) -> str | None:
    """None when a call to base_url may go ahead; otherwise one sentence that says why not.

    Check the switch first. Then compare the host of base_url with allowed_hosts (exact match, ignoring capital letters).
    Start every sentence with BLOCKED. A url with no host is never allowed.
    """
    if not sw.external:
        return BLOCKED + "EXTERNAL_MODEL_CALLS is off, so nothing is sent to a model endpoint"
    host = (urlsplit(base_url).hostname or "").lower()
    if not host or host not in {h.strip().lower() for h in allowed_hosts}:
        return BLOCKED + f"{host or 'this address'} is not on the list of hosts the customer approved for model calls"
    return None


class Egress:
    """The question ModelClient asks before every call. `read_switches` is for tests; the default reads the database."""

    def __init__(self, cfg: Settings, read_switches=None):
        self._cfg = cfg
        self._read = read_switches or self._from_database

    def _from_database(self) -> Switches:
        conn = ticket_store.connect(self._cfg.db_dsn)
        try:
            return switches.read(conn, self._cfg)
        finally:
            conn.close()

    def refusal(self, base_url: str) -> str | None:
        try:
            now = self._read()
        except Exception as e:  # the database is down, the table is missing: no answer means no call
            return BLOCKED + f"the switches could not be read ({type(e).__name__}), so no call is made"
        return decide(now, base_url, self._cfg.model_allowed_hosts)
