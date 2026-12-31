"""The only code that talks to the ticketing system."""
from __future__ import annotations

import time

import httpx

from ..logs import JsonLog
from ..observe import tracing


class TicketNotFound(Exception):
    pass


class SourceUnavailable(Exception):
    pass


class TicketingClient:
    def __init__(self, base_url: str, token: str, timeout: float, log: JsonLog):
        self._http = httpx.Client(base_url=base_url, headers={"Authorization": f"Bearer {token}"}, timeout=timeout)
        self._log = log

    def _get(self, path: str, correlation_id: str, **params) -> dict:
        start, status = time.perf_counter(), None
        name = tracing.template(path)
        with tracing.span(f"GET {name}", "connector", "client", {"http.request.method": "GET", "url.template": name}):  # module 16
            try:
                r = self._http.get(path, params=params, headers=tracing.inject_headers({"X-Correlation-ID": correlation_id}))
                status = r.status_code
            except httpx.HTTPError as e:
                raise SourceUnavailable(f"the ticketing system did not answer ({type(e).__name__})") from e
            finally:
                tracing.annotate({"http.response.status_code": status})
                if status is None or status >= 500 or status == 429:
                    tracing.fail()
                self._log.write("ticketing_call", correlation_id=correlation_id, path=path, status=status,
                                duration_ms=round((time.perf_counter() - start) * 1000, 1))
        if status == 404:
            raise TicketNotFound(path)
        if status != 200:
            raise SourceUnavailable(f"the ticketing system answered {status}")
        return r.json()

    def get_ticket(self, ticket_id: str, correlation_id: str) -> dict:
        return self._get(f"/tickets/{ticket_id}", correlation_id)

    def list_tickets(self, correlation_id: str, limit: int = 20, cursor: str | None = None) -> dict:
        params = {"limit": limit, **({"cursor": cursor} if cursor else {})}
        return self._get("/tickets", correlation_id, **params)
