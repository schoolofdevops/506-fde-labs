"""Reads tickets from the ticketing system, one page at a time, and (from module 11) adds a note to a ticket.

The only connector code that makes HTTP calls.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field

import httpx

from ..logs import JsonLog
from ..observe import tracing
from ..settings import Settings


class SourceUnavailable(Exception):
    """The ticketing system could not give us what we asked for."""


class NoSuchTicket(Exception):
    """The ticketing system has no ticket with that id."""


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

    def _send(self, path: str, correlation_id: str, params: dict, method: str = "GET", body: dict | None = None) -> httpx.Response:
        """One call to the ticketing system, logged. Returns the answer whatever its status; raises only when there is none."""
        start, status = time.perf_counter(), None
        name = tracing.template(path)
        with tracing.span(f"{method} {name}", "connector", "client", {"http.request.method": method, "url.template": name}):  # module 16
            try:
                response = self._http.request(method, path, params=params, json=body,
                                              headers=tracing.inject_headers({"X-Correlation-ID": correlation_id}))
                status = response.status_code
                return response
            except httpx.HTTPError as e:
                raise SourceUnavailable(f"the ticketing system did not answer ({type(e).__name__})") from e
            finally:
                tracing.annotate({"http.response.status_code": status})
                if status is None or status >= 500 or status == 429:
                    tracing.fail()
                self._log.write("connector_call", correlation_id=correlation_id, method=method, path=path, status=status,
                                duration_ms=round((time.perf_counter() - start) * 1000, 1))

    def _wait_seconds(self, response: httpx.Response, retry: int) -> float:
        """How long to wait before retry number `retry` (0, 1, 2): what Retry-After says, else a doubling backoff."""
        header = response.headers.get("Retry-After", "")
        wait = float(header) if header.isdigit() else self._cfg.retry_backoff_seconds * 2 ** retry
        return min(wait, self._cfg.retry_wait_cap_seconds)

    def _get(self, path: str, correlation_id: str, **params) -> dict:
        for retry in range(self._cfg.max_retries + 1):
            response = self._send(path, correlation_id, params)
            if response.status_code == 200:
                return response.json()
            if response.status_code not in (429, 503):
                raise SourceUnavailable(f"the ticketing system answered {response.status_code}")  # waiting will not help
            if retry == self._cfg.max_retries:
                raise SourceUnavailable(f"the ticketing system answered {response.status_code} (gave up after {retry} retries)")
            wait = self._wait_seconds(response, retry)
            self._log.write("connector_retry", correlation_id=correlation_id, path=path, retry=retry + 1, wait_seconds=wait)
            self.stats.retries += 1
            self._sleep(wait)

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
        items, cursor = [], None
        for _ in range(self._cfg.max_pages):
            page = self.list_tickets(since=since, cursor=cursor, correlation_id=correlation_id)
            items += page.items
            cursor = page.next_cursor
            if cursor is None:  # the cursor ends the walk, not the size of the page
                return items
        raise SourceUnavailable(f"still getting a next page after {self._cfg.max_pages} pages")

    # --- module 11: the one write ---------------------------------------------------------------------------

    def notes(self, ticket_id: str, correlation_id: str = "-", external_ref: str | None = None) -> list[dict]:
        """The notes the ticketing system holds for one ticket, oldest first. With external_ref: only notes carrying it."""
        return self._get(f"/tickets/{ticket_id}/notes", correlation_id, **({"external_ref": external_ref} if external_ref else {}))["items"]

    def find_note(self, ticket_id: str, idempotency_key: str, correlation_id: str = "-") -> dict | None:
        """The note that was written with this key, or None. The key travels with the note as its external_ref."""
        found = self.notes(ticket_id, correlation_id, external_ref=idempotency_key)
        return found[0] if found else None

    def add_note(self, ticket_id: str, body: str, idempotency_key: str, author: str = "svc-sync", correlation_id: str = "-") -> dict:
        """Add one note to a ticket. Returns the note as the ticketing system stored it.

        A write is not retried the way a read is. On 429 the system says it did not process the request, so waiting
        and sending again is safe. On any other failure nobody knows whether the note exists, so this raises and
        the caller decides. The ticketing system does not remove duplicates for us: it stores what it is sent.
        """
        payload = {"body": body, "author": author, "external_ref": idempotency_key}
        for retry in range(self._cfg.max_retries + 1):
            response = self._send(f"/tickets/{ticket_id}/notes", correlation_id, {}, method="POST", body=payload)
            if response.status_code == 201:
                return response.json()
            if response.status_code == 404:
                raise NoSuchTicket(ticket_id)
            if response.status_code != 429 or retry == self._cfg.max_retries:
                raise SourceUnavailable(f"the ticketing system answered {response.status_code} to a note; it may or may not have stored it")
            wait = self._wait_seconds(response, retry)
            self._log.write("connector_retry", correlation_id=correlation_id, path=f"/tickets/{ticket_id}/notes", retry=retry + 1, wait_seconds=wait)
            self.stats.retries += 1
            self._sleep(wait)
