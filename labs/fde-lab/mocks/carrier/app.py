"""Mock carrier API for customer pack one. Seeded and deterministic.

GET  /events?cursor=&limit=   scan events, cursor paginated (25 per page)
GET  /health                  {"status": "ok", "as_of": ...}
POST /_lab/reset              clear any fault
POST /_lab/fault              {"fault": "rate_limit"} answers the next page request with 429 once; "off" clears it
"""
from __future__ import annotations

from fastapi import FastAPI, HTTPException
from fastapi.responses import JSONResponse

from .seed import AS_OF, events

PAGE_SIZE = 25
EVENTS = events()


def create_app() -> FastAPI:
    app = FastAPI(title="Carrier API (synthetic)")
    state = {"rate_limit_armed": False}

    @app.get("/health")
    def health():
        return {"status": "ok", "as_of": AS_OF}

    @app.get("/events")
    def list_events(cursor: str | None = None, limit: int = PAGE_SIZE):
        limit = max(1, min(limit, PAGE_SIZE))
        start = 0
        if cursor:
            if not (cursor.startswith("c") and cursor[1:].isdigit()):
                raise HTTPException(status_code=400, detail="bad cursor")
            start = int(cursor[1:])
        if state["rate_limit_armed"]:
            state["rate_limit_armed"] = False
            return JSONResponse(status_code=429, headers={"Retry-After": "1"}, content={"error": "rate_limited"})
        nxt = start + limit
        return {"items": EVENTS[start:nxt], "next_cursor": f"c{nxt}" if nxt < len(EVENTS) else None}

    @app.post("/_lab/reset")
    def reset():
        state["rate_limit_armed"] = False
        return {"status": "reset"}

    @app.post("/_lab/fault")
    def fault(body: dict):
        name = body.get("fault")
        if name not in ("rate_limit", "off"):
            raise HTTPException(status_code=400, detail="this mock supports rate_limit and off")
        state["rate_limit_armed"] = name == "rate_limit"
        return {"status": "ok", "fault": name}

    return app


app = create_app()
