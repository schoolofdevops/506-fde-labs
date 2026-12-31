"""One reader for every source. The page walk and the retry are the connector's own code (app/connector/source.py), unchanged;
only the question put to the source (path, parameter names, token) and the meaning of a record come from the profile.

run(profile, base_url, token, log_path)  reads every page, maps each record, counts a repeat once and returns the counts. Nothing is stored:
app.synced_tickets pins the Corvane id form and needs a customer, which a record from another source may not have.
"""
from __future__ import annotations

import time
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

import httpx

from ..connector.filelog import FileLog
from ..connector.source import Page, TicketSource
from ..settings import Settings
from . import mapping
from .profile import Profile


class ProfiledSource(TicketSource):
    """TicketSource with the question put to the source taken from a profile. `read_all`, `_get` and `_wait_seconds` are inherited as they are."""

    def __init__(self, profile: Profile, base_url: str, token: str, log: FileLog, transport: httpx.BaseTransport | None = None, sleep=time.sleep):
        cfg = Settings(ticketing_base_url=base_url, ticketing_api_token=token or "none", log_file=log.path, page_size=profile.page_size,
                       max_retries=profile.max_retries, retry_backoff_seconds=profile.backoff_seconds,
                       retry_wait_cap_seconds=profile.wait_cap_seconds)
        super().__init__(cfg, log, transport=transport, sleep=sleep)
        self.profile = profile
        if profile.auth == "none" and "Authorization" in self._http.headers:
            del self._http.headers["Authorization"]

    def list_tickets(self, since: str | None = None, cursor: str | None = None, correlation_id: str = "-") -> Page:
        p = self.profile
        params: dict = {p.limit_param: p.page_size}
        if since and p.since_param:
            params[p.since_param] = since
        if cursor:
            params[p.cursor_param] = cursor
        body = self._get(p.list_path, correlation_id, **params)
        self.stats.pages += 1
        return Page(items=body[p.items_key], next_cursor=body.get(p.next_key))


@dataclass
class Result:
    source_count: int = 0
    mapped: list[dict] = field(default_factory=list)
    repeats: int = 0
    held: list[tuple[dict, str, str]] = field(default_factory=list)
    pages: int = 0
    retries: int = 0

    @property
    def balanced(self) -> bool:
        return self.source_count == len(self.mapped) + self.repeats + len(self.held)

    @property
    def by_reason(self) -> dict[str, int]:
        return dict(sorted(Counter(reason for _, reason, _ in self.held).items()))


def run(profile: Profile, base_url: str, token: str = "", log_path: Path = Path("var/reuse.log"), sleep=time.sleep,
        transport: httpx.BaseTransport | None = None) -> Result:
    """Read every record the source has, with the profile's own settings. Raises connector.source.SourceUnavailable when the source cannot be read."""
    source = ProfiledSource(profile, base_url, token, FileLog(log_path, service="reuse"), transport=transport, sleep=sleep)
    records = source.read_all(correlation_id=f"reuse-{profile.name}")
    result = Result(source_count=len(records), pages=source.stats.pages, retries=source.stats.retries)
    seen: dict[tuple[str, str], tuple] = {}
    for raw in records:
        canonical, why = mapping.map_record(raw, profile)
        if why is not None:
            result.held.append((raw, why[0], why[1]))
            continue
        key = (canonical["id"], canonical["modified_at"])
        content = tuple(str(raw.get(f, "")) for f in profile.compare)
        if key not in seen:
            seen[key] = content
            result.mapped.append(canonical)
        elif seen[key] == content:
            result.repeats += 1
        else:
            result.held.append((raw, "conflicting_copies", f"id {canonical['id']} arrived twice with the same time and different content"))
    return result
