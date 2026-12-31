"""A source profile: the facts about one source, as data. Standard library only, no database, no network.

A profile has 26 settings in three groups, written in a TOML file under `deliverables/support/profiles/`:

  [request]  where the records are and how to ask for them (path, names of the parameters, token or none, page size, where the address comes from)
  [retry]    how patient to be with a source that says "slow down" (tries, first wait, longest wait)
  [record]   what a record is called in this source: which field is the id, what an id looks like, which words are statuses, how time is written

`from_code()` reads the same facts out of the connector that was written for Corvane (modules 8 to 21), so the first profile is not typed by hand.
"""
from __future__ import annotations

import inspect
import json
import re
import tomllib
from dataclasses import dataclass
from pathlib import Path

TIME_FORMATS = ("utc_z", "iso_offset")
AUTHS = ("bearer", "none")
PROFILE_DIR = Path("deliverables") / "support" / "profiles"

# (group, name, kind): kind is text, count (whole number), seconds (number) or names (a list of words)
SETTINGS = (
    ("request", "list_path", "text"), ("request", "items_key", "text"), ("request", "next_key", "text"),
    ("request", "cursor_param", "text"), ("request", "limit_param", "text"), ("request", "since_param", "text"),
    ("request", "auth", "text"), ("request", "page_size", "count"), ("request", "base_url_env", "text"),
    ("request", "base_url_default", "text"), ("request", "token_env", "text"),
    ("retry", "max_retries", "count"), ("retry", "backoff_seconds", "seconds"), ("retry", "wait_cap_seconds", "seconds"),
    ("record", "id_field", "text"), ("record", "id_pattern", "text"), ("record", "title_field", "text"),
    ("record", "status_field", "text"), ("record", "time_field", "text"), ("record", "created_field", "text"),
    ("record", "time_format", "text"), ("record", "kind_field", "text"), ("record", "account_field", "text"),
    ("record", "required", "names"), ("record", "compare", "names"), ("record", "statuses", "names"),
)
NAMES = tuple(n for _, n, _ in SETTINGS)
BLANK_OK = {"since_param": "the source has no time filter", "token_env": "the source needs no token",
            "created_field": "the source has one time only", "account_field": "the source names no customer"}
HINTS = {
    "list_path": "the path that lists the records", "items_key": "the key that holds the list in the answer", "next_key": "the key that holds the next cursor",
    "cursor_param": "the query parameter that carries the cursor", "limit_param": "the query parameter that sets the page size",
    "auth": "bearer or none", "base_url_env": "the environment variable that holds the address", "base_url_default": "the address when it is not set",
    "id_field": "the field that identifies a record", "id_pattern": "a regular expression every id must match", "title_field": "the field read as the title",
    "status_field": "the field that holds the status", "time_field": "the field that says when the record last changed", "time_format": "utc_z or iso_offset",
    "kind_field": "the field read as the kind", "required": "the fields a record must have", "compare": "the fields that tell a repeat from a conflict",
    "statuses": "every word the status field may hold", "page_size": "records asked for per page", "max_retries": "tries after the first", "backoff_seconds": "first wait, in seconds",
    "wait_cap_seconds": "longest wait, in seconds",
}


class ProfileError(Exception):
    """A profile file or the connector's text could not be read."""


@dataclass(frozen=True)
class Profile:
    name: str
    list_path: str
    items_key: str
    next_key: str
    cursor_param: str
    limit_param: str
    since_param: str
    auth: str
    page_size: int
    base_url_env: str
    base_url_default: str
    token_env: str
    max_retries: int
    backoff_seconds: float
    wait_cap_seconds: float
    id_field: str
    id_pattern: str
    title_field: str
    status_field: str
    time_field: str
    created_field: str
    time_format: str
    kind_field: str
    account_field: str
    required: tuple[str, ...]
    compare: tuple[str, ...]
    statuses: tuple[str, ...]

    @property
    def id_re(self) -> "re.Pattern[str]":
        return re.compile(self.id_pattern)


def from_dict(d: dict, name: str = "") -> Profile:
    """A Profile from the nested dict a profile file reads into. Raises ProfileError when a setting is missing or has the wrong kind of value."""
    values: dict = {"name": str(d.get("name", name))}
    for group, setting, kind in SETTINGS:
        if setting not in d.get(group, {}):
            raise ProfileError(f"[{group}] has no setting {setting}")
        v = d[group][setting]
        if kind == "names":
            if not isinstance(v, list) or not all(isinstance(x, str) for x in v):
                raise ProfileError(f"{setting} must be a list of words")
            v = tuple(v)
        elif kind == "count":
            if isinstance(v, bool) or not isinstance(v, int):
                raise ProfileError(f"{setting} must be a whole number")
        elif kind == "seconds":
            if isinstance(v, bool) or not isinstance(v, (int, float)):
                raise ProfileError(f"{setting} must be a number")
            v = float(v)
        elif not isinstance(v, str):
            raise ProfileError(f"{setting} must be text")
        values[setting] = v
    return Profile(**values)


def read_dict(path: Path) -> dict:
    try:
        return tomllib.loads(Path(path).read_text(encoding="utf-8"))
    except OSError:
        raise ProfileError(f"{path} is not there (uv run python -m app.reuse init)")
    except tomllib.TOMLDecodeError as e:
        raise ProfileError(f"{path} is not valid TOML ({e})")


def load(path: Path) -> Profile:
    p = Path(path)
    return from_dict(read_dict(p), p.stem)


def shown(value) -> str:
    """One setting as text for a table: lists joined with a comma and a space."""
    if isinstance(value, (list, tuple)):
        return ", ".join(str(v) for v in value)
    return str(value)


def _problem(setting: str, kind: str, value) -> str | None:
    blank = value in ("", [], ())
    if blank:
        return None if setting in BLANK_OK else f"blank: {HINTS[setting]}"
    if kind == "count" and (not isinstance(value, int) or isinstance(value, bool) or value < (0 if setting == "max_retries" else 1)):
        return f"wrong: {HINTS[setting]} must be a whole number" + (" of 0 or more" if setting == "max_retries" else " of 1 or more")
    if kind == "seconds" and (isinstance(value, bool) or not isinstance(value, (int, float)) or value <= 0):
        return f"wrong: {HINTS[setting]} must be more than 0"
    if kind == "names" and not (isinstance(value, list) and all(isinstance(x, str) and x for x in value)):
        return "wrong: a list of words"
    if kind == "text" and not isinstance(value, str):
        return "wrong: text"
    if setting == "auth" and value not in AUTHS:
        return f"wrong: use one of {', '.join(AUTHS)}"
    if setting == "time_format" and value not in TIME_FORMATS:
        return f"wrong: use one of {', '.join(TIME_FORMATS)}"
    if setting == "id_pattern":
        try:
            re.compile(value)
        except re.error as e:
            return f"wrong: not a regular expression ({e})"
    return None


def rows(d: dict) -> list[tuple[str, str, str]]:
    """(setting, value as text, check) for every setting, in order. The check is `ok`, `blank: ...` or `wrong: ...`. Works on a file with blanks."""
    out = []
    for group, setting, kind in SETTINGS:
        value = d.get(group, {}).get(setting, "")
        problem = _problem(setting, kind, value)
        out.append((setting, shown(value), problem or "ok"))
    record = d.get("record", {})
    for i, (setting, text, check) in enumerate(out):
        if setting == "required" and check == "ok":
            missing = [record[f] for f in ("id_field", "status_field", "time_field") if record.get(f) and record[f] not in record["required"]]
            if missing:
                out[i] = (setting, text, "wrong: it must include " + ", ".join(missing))
    return out


def problems(d: dict) -> list[tuple[str, str]]:
    return [(s, c) for s, _, c in rows(d) if c != "ok"]


def summary(d: dict) -> str:
    """The words for a profile that is not finished: `16 blank settings`, `2 settings to fix`, or both."""
    found = problems(d)
    blank = sum(1 for _, c in found if c.startswith("blank"))
    wrong = len(found) - blank
    parts = []
    if blank:
        parts.append(f"{blank} blank setting{'s' if blank != 1 else ''}")
    if wrong:
        parts.append(f"{wrong} setting{'s' if wrong != 1 else ''} to fix")
    return " and ".join(parts)


# --- the first profile, read out of the connector written for Corvane -----------------------------------------------

def _found(pattern: str, text: str, what: str) -> str:
    m = re.search(pattern, text)
    if not m:
        raise ProfileError(f"the connector's source no longer says {what}: update app/reuse/profile.py")
    return m.group(1)


def from_code() -> Profile:
    """The Corvane profile as the carried connector (app/connector) has it: its constants, its Settings defaults and the names in `list_tickets`."""
    from ..connector import rules
    from ..connector.source import TicketSource
    from ..settings import Settings
    text = inspect.getsource(TicketSource.list_tickets)
    return Profile(
        name="corvane",
        list_path=_found(r'self\._get\("(/[a-z]+)"', text, "the list path"),
        items_key=_found(r'Page\(items=body\["(\w+)"\]', text, "the items key"),
        next_key=_found(r'next_cursor=body\.get\("(\w+)"\)', text, "the next key"),
        cursor_param=_found(r'if cursor:\s*\n\s*params\["(\w+)"\] = cursor', text, "the cursor parameter"),
        limit_param=_found(r'params = \{"(\w+)": self\._cfg\.page_size\}', text, "the limit parameter"),
        since_param=_found(r'if since:\s*\n\s*params\["(\w+)"\] = since', text, "the time filter"),
        auth="bearer", page_size=Settings.page_size, base_url_env="TICKETING_BASE_URL", base_url_default="http://127.0.0.1:8610",
        token_env="TICKETING_API_TOKEN", max_retries=Settings.max_retries, backoff_seconds=Settings.retry_backoff_seconds,
        wait_cap_seconds=Settings.retry_wait_cap_seconds,
        id_field="id", id_pattern=rules.TICKET_ID.pattern, title_field="subject", status_field="status", time_field="modified_at",
        created_field="created_at", time_format="utc_z", kind_field="category", account_field="customer",
        required=tuple(rules.REQUIRED), compare=("customer", "category", "subject", "status"), statuses=tuple(sorted(rules.STATUSES)),
    )


def to_dict(p: Profile) -> dict:
    out: dict = {"name": p.name}
    for group, setting, _ in SETTINGS:
        v = getattr(p, setting)
        out.setdefault(group, {})[setting] = list(v) if isinstance(v, tuple) else v
    return out


def render(p: Profile, comment: str) -> str:
    """The profile as TOML text, with a comment on top."""
    lines = [f"# {comment}", f"name = {json.dumps(p.name)}"]
    for group in ("request", "retry", "record"):
        lines += ["", f"[{group}]"]
        for g, setting, kind in SETTINGS:
            if g != group:
                continue
            v = getattr(p, setting)
            text = "[" + ", ".join(json.dumps(x) for x in v) + "]" if kind == "names" else json.dumps(v) if kind in ("text", "count") else repr(float(v))
            lines.append(f"{setting} = {text}")
    return "\n".join(lines) + "\n"
