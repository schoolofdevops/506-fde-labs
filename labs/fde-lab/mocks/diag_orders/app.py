"""Mock orders API for the module 1 diagnostic. Seeded and deterministic: the same ids on every machine.

GET  /orders?cursor=&limit=   a page of orders, cursor paginated (10 per page)
GET  /health                  {"status": "ok"}
POST /_lab/reset              back to the seeded state (the 429 is armed again)
POST /_lab/fault              {"fault": "rate_limit"} arms the 429, {"fault": "off"} disarms it

The first request for page 2 is answered with 429 and `Retry-After: 1`, once per server start, to
break a client that does not wait and retry.
"""
from __future__ import annotations

from fastapi import FastAPI, HTTPException
from fastapi.responses import JSONResponse

REGIONS = ("north", "south", "east", "west")
PAGE_SIZE = 10
RETRY_AFTER_SECONDS = 1


def seed_orders() -> list[dict]:
    orders = []
    for i in range(1, 24):
        orders.append(
            {
                "id": f"ORD-{i:05d}",
                "region": REGIONS[(i * 3 + 1) % 4],
                "amount": round(35 + (i * 53) % 120 + (i % 4) * 0.25, 2),
                "placed_at": f"2026-11-{1 + (i * 5) % 28:02d}T09:{(i * 7) % 60:02d}:00Z",
            }
        )
    return orders


ORDERS = seed_orders()


def create_app() -> FastAPI:
    app = FastAPI(title="Orders API (synthetic)")
    state = {"rate_limit_armed": True}

    @app.get("/health")
    def health():
        return {"status": "ok"}

    @app.get("/orders")
    def orders(cursor: str | None = None, limit: int = PAGE_SIZE):
        limit = max(1, min(limit, PAGE_SIZE))
        start = 0
        if cursor:
            if not (cursor.startswith("c") and cursor[1:].isdigit()):
                raise HTTPException(status_code=400, detail="bad cursor")
            start = int(cursor[1:])
        if start >= PAGE_SIZE and state["rate_limit_armed"]:
            state["rate_limit_armed"] = False
            return JSONResponse(
                status_code=429,
                headers={"Retry-After": str(RETRY_AFTER_SECONDS)},
                content={"error": "rate_limited", "retry_after_seconds": RETRY_AFTER_SECONDS},
            )
        items = ORDERS[start : start + limit]
        nxt = start + limit
        return {"items": items, "next_cursor": f"c{nxt}" if nxt < len(ORDERS) else None}

    @app.post("/_lab/reset")
    def reset():
        state["rate_limit_armed"] = True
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
