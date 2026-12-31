"""Reads tickets from the ticketing system, one page at a time. The only connector code that makes HTTP calls."""
from __future__ import annotations

import time
from dataclasses import dataclass, field

import httpx

from ..logs import JsonLog
from ..settings import Settings


class SourceUnavailable(Exception):
    """The ticketing system could not give us what we asked for."""


@dataclass
class Page:
    items: list[dict]
    next_cursor: str | None


@dataclass
class ReadStats:
    pages: int = 0
    retries: int = 0
    waited: list[float] = field(default_factory=list)


class TicketSource:
    def __init__(self, settings: Settings, log: JsonLog, transport: httpx.BaseTransport | None = None, sleep=time.sleep):
        self._cfg, self._log, self._sleep = settings, log, sleep
        self._http = httpx.Client(base_url=settings.ticketing_base_url, timeout=settings.request_timeout, transport=transport,
                                  headers={"Authorization": f"Bearer {settings.ticketing_api_token}"})
        self.stats = ReadStats()

    def _send(self, path: str, correlation_id: str, params: dict) -> httpx.Response:
        """One call to the ticketing system, logged. Returns the answer whatever its status; raises only when there is none."""
        start, status = time.perf_counter(), None
        try:
            response = self._http.get(path, params=params, headers={"X-Correlation-ID": correlation_id})
            status = response.status_code
            return response
        except httpx.HTTPError as e:
            raise SourceUnavailable(f"the ticketing system did not answer ({type(e).__name__})") from e
        finally:
            self._log.write("connector_call", correlation_id=correlation_id, path=path, status=status,
                            duration_ms=round((time.perf_counter() - start) * 1000, 1))

    def _get(self, path: str, correlation_id: str, **params) -> dict:
        response = self._send(path, correlation_id, params)
        if response.status_code != 200:
            raise SourceUnavailable(f"the ticketing system answered {response.status_code}")
        return response.json()

    def list_tickets(self, since: str | None = None, cursor: str | None = None, correlation_id: str = "-") -> Page:
        params = {"limit": self._cfg.page_size}
        if since:
            params["modified_since"] = since
        if cursor:
            params["cursor"] = cursor
        body = self._get("/tickets", correlation_id, **params)
        self.stats.pages += 1
        return Page(items=body["items"], next_cursor=body.get("next_cursor"))

    def get_ticket(self, ticket_id: str, correlation_id: str = "-") -> dict:
        return self._get(f"/tickets/{ticket_id}", correlation_id)

    def read_all(self, since: str | None = None, correlation_id: str = "-") -> list[dict]:
        """Every ticket modified at or after `since` (all of them when it is None)."""
        page = self.list_tickets(since=since, correlation_id=correlation_id)
        return page.items
