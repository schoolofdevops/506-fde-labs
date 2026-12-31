"""Mock ticketing API for customer pack two (the customer's sandbox). Seeded and deterministic. All data is synthetic.

GET  /health                      {"status": "ok", "as_of": ...}              no token needed
GET  /tickets?cursor=&limit=      tickets without events, cursor paginated (20 by default)
GET  /tickets/{ticket_id}         one ticket with its events
POST /_lab/reset                  clear any fault
POST /_lab/throttle               {"on": true} answers every list read (GET /tickets) with 429 and Retry-After: 1 until {"on": false} (module 17)
POST /_lab/fault                  {"fault": "rate_limit"} answers the next ticket request with 429 once; "off" clears every fault
                                  {"fault": "duplicate_events"} repeats records in the list until "off" (module 8)
                                  {"fault": "schema_change"} sends updated_at in the list instead of modified_at until "off" (module 8)
GET  /tickets also takes modified_since=<UTC time>: only tickets modified at or after that time (module 8)
POST /tickets/{ticket_id}/notes   add an internal note: {"body", "author", "external_ref"} -> 201 with the stored note (module 11)
GET  /tickets/{ticket_id}/notes   the notes of one ticket, oldest first; ?external_ref= keeps only notes carrying that value
                                  {"fault": "drop_next_response"} stores the next note and loses the answer (500) once (module 11)
The sandbox stores every note it is sent. It does not remove duplicates. /_lab/reset also empties the notes.

Every /tickets call needs `Authorization: Bearer <token>`. Every request is logged as one JSON line
(see var/ticketing.log) with the X-Correlation-ID it carried, or one the mock made up.
"""
from __future__ import annotations

import json
import os
import re
import threading
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from .seed import AS_OF, TOKEN_DEFAULT, tickets

DEFAULT_PAGE = 20
MAX_PAGE = 50  # the real limit. The customer's specification says something else.
MAX_NOTE = 5000
LAB_DIR = Path(__file__).resolve().parent.parent.parent
_CID = re.compile(r"^[A-Za-z0-9._-]{1,64}$")


def create_app(log_file=None, token: str | None = None) -> FastAPI:
    all_tickets = tickets()
    by_id = {t["id"]: t for t in all_tickets}
    token = token or os.environ.get("TICKETING_SANDBOX_TOKEN", TOKEN_DEFAULT)
    log_path = Path(log_file or os.environ.get("TICKETING_LOG_FILE") or LAB_DIR / "var" / "ticketing.log")
    lock = threading.Lock()
    state = {"rate_limit_armed": False, "duplicate_events": False, "schema_change": False, "drop_next": False, "throttle_list": False}
    notes: dict[str, list[dict]] = {}
    app = FastAPI(title="Ticketing API sandbox (synthetic)")

    def write_log(**fields):
        line = json.dumps({"ts": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ"), "service": "ticketing", **fields})
        with lock:
            log_path.parent.mkdir(parents=True, exist_ok=True)
            with log_path.open("a", encoding="utf-8") as f:
                f.write(line + "\n")
        print(line, flush=True)

    @app.middleware("http")
    async def correlate_and_log(request: Request, call_next):
        sent = request.headers.get("X-Correlation-ID", "")
        cid = sent if _CID.match(sent) else uuid.uuid4().hex[:12]
        start = time.perf_counter()
        if request.url.path.startswith("/tickets"):
            if request.headers.get("Authorization") != f"Bearer {token}":
                response = JSONResponse(status_code=401, content={"error": "unauthorized"})
            elif state["throttle_list"] and request.url.path == "/tickets":  # module 17: the bulk read is limited, single-ticket reads are not
                response = JSONResponse(status_code=429, headers={"Retry-After": "1"}, content={"error": "rate_limited"})
            elif state["rate_limit_armed"]:
                state["rate_limit_armed"] = False
                response = JSONResponse(status_code=429, headers={"Retry-After": "1"}, content={"error": "rate_limited"})
            else:
                response = await call_next(request)
        else:
            response = await call_next(request)
        response.headers["X-Correlation-ID"] = cid
        write_log(event="request", correlation_id=cid, method=request.method, path=request.url.path,
                  status=response.status_code, duration_ms=round((time.perf_counter() - start) * 1000, 1))
        return response

    @app.get("/health")
    def health():
        return {"status": "ok", "as_of": AS_OF}

    @app.get("/tickets")
    def list_tickets(cursor: str | None = None, limit: int = DEFAULT_PAGE, modified_since: str | None = None):
        limit = max(1, min(limit, MAX_PAGE))
        start = 0
        if cursor:
            if not (cursor.startswith("c") and cursor[1:].isdigit()):
                return JSONResponse(status_code=400, content={"error": "bad_cursor"})
            start = int(cursor[1:])
        pool = all_tickets
        if modified_since is not None:
            try:
                since = datetime.strptime(modified_since, "%Y-%m-%dT%H:%M:%SZ").strftime("%Y-%m-%dT%H:%M:%SZ")
            except ValueError:
                return JSONResponse(status_code=400, content={"error": "bad_modified_since"})
            pool = [t for t in all_tickets if t["modified_at"] >= since]
        nxt = start + limit
        items = [{k: v for k, v in t.items() if k != "events"} for t in pool[start:nxt]]
        has_next = nxt < len(pool)
        if state["duplicate_events"] and items:
            # Offset paging that shifts under the reader: the last record of a full page comes again at the top of
            # the next one, and one ticket arrives twice with the same modified_at but a different status.
            if has_next:
                items.append(dict(items[-1]))
            twin = next((t for t in items if t["id"] == all_tickets[12]["id"]), None)
            if twin is not None:
                items.append({**twin, "status": "resolved" if twin["status"] != "resolved" else "open"})
        if state["schema_change"]:
            items = [{("updated_at" if k == "modified_at" else k): v for k, v in t.items()} for t in items]
        return {"items": items, "next_cursor": f"c{nxt}" if has_next else None}

    @app.get("/tickets/{ticket_id}")
    def one_ticket(ticket_id: str):
        t = by_id.get(ticket_id)
        if t is None:
            return JSONResponse(status_code=404, content={"error": "not_found"})
        return t

    @app.get("/tickets/{ticket_id}/notes")
    def list_notes(ticket_id: str, external_ref: str | None = None):
        if ticket_id not in by_id:
            return JSONResponse(status_code=404, content={"error": "not_found"})
        return {"items": [n for n in notes.get(ticket_id, []) if external_ref is None or n["external_ref"] == external_ref]}

    @app.post("/tickets/{ticket_id}/notes")
    def add_note(ticket_id: str, body: dict):
        if ticket_id not in by_id:
            return JSONResponse(status_code=404, content={"error": "not_found"})
        text = body.get("body")
        if not isinstance(text, str) or not text.strip() or len(text) > MAX_NOTE:
            return JSONResponse(status_code=400, content={"error": "bad_note"})
        with lock:
            count = sum(len(v) for v in notes.values()) + 1
            note = {"id": f"NOTE-{count:04d}", "ticket_id": ticket_id, "body": text, "author": str(body.get("author") or "unknown"),
                    "external_ref": body.get("external_ref"), "created_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}
            notes.setdefault(ticket_id, []).append(note)
        if state["drop_next"]:  # the note is stored; only the answer is lost
            state["drop_next"] = False
            return JSONResponse(status_code=500, content={"error": "internal", "detail": "answer dropped by the lab fault switch"})
        return JSONResponse(status_code=201, content=note)

    @app.post("/_lab/reset")
    def reset():
        state.update(rate_limit_armed=False, duplicate_events=False, schema_change=False, drop_next=False, throttle_list=False)
        notes.clear()
        return {"status": "reset"}

    @app.post("/_lab/throttle")
    def throttle(body: dict):
        """Module 17: switch the 429 on every list read on or off. Nothing else changes."""
        on = body.get("on")
        if not isinstance(on, bool):
            return JSONResponse(status_code=400, content={"error": "send {\"on\": true} or {\"on\": false}"})
        state["throttle_list"] = on
        return {"status": "ok", "throttle": on}

    @app.post("/_lab/fault")
    def fault(body: dict):
        name = body.get("fault")
        if name not in ("rate_limit", "duplicate_events", "schema_change", "drop_next_response", "off"):
            return JSONResponse(status_code=400, content={"error": "this mock supports rate_limit, duplicate_events, schema_change, drop_next_response and off"})
        if name == "off":
            state.update(rate_limit_armed=False, duplicate_events=False, schema_change=False, drop_next=False)
        elif name == "drop_next_response":
            state["drop_next"] = True
        elif name == "rate_limit":
            state["rate_limit_armed"] = True
        else:
            state[name] = True
        return {"status": "ok", "fault": name}

    return app


app = create_app()
