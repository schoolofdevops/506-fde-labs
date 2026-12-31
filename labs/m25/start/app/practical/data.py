"""Where the practical reads its facts: the practice ERP over HTTP, the pack's files, the rules as data. Standard library only."""
from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from pathlib import Path

DEFAULT_TOKEN = "lab-erp-token-not-real"        # a placeholder for the practice ERP, not a secret
DEFAULT_URL = "http://127.0.0.1:8612"
PROFILE_FILE = Path("deliverables") / "purchasing" / "profiles" / "erp.toml"
DELIVERABLES = Path("deliverables") / "purchasing"
LAB = Path(os.environ.get("FDE_LAB_ROOT") or ".")
PACK = LAB / "packs" / "purchasing"


class ErpDown(Exception):
    """The practice ERP did not answer."""


def rules() -> dict:
    return json.loads((PACK / "docs" / "practical.rules.json").read_text(encoding="utf-8"))


def scoring() -> dict:
    return json.loads((PACK / "docs" / "scoring.json").read_text(encoding="utf-8"))


def base_url() -> str:
    return os.environ.get("ERP_BASE_URL") or DEFAULT_URL


def token() -> str:
    return os.environ.get("ERP_API_TOKEN") or DEFAULT_TOKEN


def _open(method: str, path: str, with_token: bool = True):
    req = urllib.request.Request(base_url() + path, method=method, data=b"{}" if method == "POST" else None)
    if with_token:
        req.add_header("Authorization", f"Bearer {token()}")
    if method == "POST":
        req.add_header("Content-Type", "application/json")
    return urllib.request.urlopen(req, timeout=10)


def status_of(method: str, path: str, with_token: bool = True) -> int:
    """The HTTP status the ERP answers with. Raises ErpDown when nothing answers."""
    try:
        with _open(method, path, with_token) as r:
            return r.status
    except urllib.error.HTTPError as e:
        return e.code
    except OSError as e:
        raise ErpDown(f"{base_url()} did not answer ({getattr(e, 'reason', e)})")


def as_of_date() -> str:
    """The day the practice ERP is frozen at (it reports it on /health, which needs no token), as YYYY-MM-DD."""
    try:
        with _open("GET", "/health", with_token=False) as r:
            return json.loads(r.read().decode("utf-8"))["as_of"][:10]
    except OSError as e:
        raise ErpDown(f"{base_url()} did not answer ({getattr(e, 'reason', e)})")


def fetch_all(path: str) -> tuple[list[dict], int]:
    """Every record of a list route and the number of pages it took, 25 a page, following the cursor."""
    rows, pages, cursor = [], 0, None
    while True:
        query = "?limit=25" + (f"&cursor={cursor}" if cursor else "")
        try:
            with _open("GET", path + query) as r:
                body = json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            raise ErpDown(f"{base_url()}{path} answered {e.code}")
        except OSError as e:
            raise ErpDown(f"{base_url()} did not answer ({getattr(e, 'reason', e)})")
        pages += 1
        rows += body["items"]
        cursor = body.get("next_cursor")
        if not cursor:
            return rows, pages
