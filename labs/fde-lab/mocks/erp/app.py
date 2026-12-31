"""Mock ERP API for customer pack three (Marlow Pumps). Seeded, deterministic and read-only.

GET  /items                 the parts, counted in each (cursor paginated)
GET  /purchase-orders       purchase orders, cursor paginated (25 per page); a delayed order can be sent again with a later promised date
GET  /inventory-snapshots   one warehouse count per item per day, in each, 28 days
GET  /health                {"status": "ok", "as_of": ...}   (no token needed)
POST /purchase-orders       always 405: the practice ERP never takes a purchase
POST /_lab/reset            clear any fault
POST /_lab/fault            {"fault": "rate_limit"} answers the next list request with 429 once; {"fault": "schema_change"} sends the field qty of
                            every purchase order as quantity (the changed supplier feed); "off" clears either

Every route except /health and /_lab/* needs `Authorization: Bearer lab-erp-token-not-real` (a placeholder, not a secret).
"""
from __future__ import annotations

from fastapi import FastAPI, Header, HTTPException
from fastapi.responses import JSONResponse

from . import seed

PAGE_SIZE = 25
TOKEN = "lab-erp-token-not-real"
DATA = {"/items": seed.items(), "/purchase-orders": seed.purchase_orders(), "/inventory-snapshots": seed.snapshots()}


def create_app() -> FastAPI:
    app = FastAPI(title="ERP API (synthetic)")
    state = {"rate_limit_armed": False, "schema_change": False}

    def page(name: str, cursor: str | None, limit: int, authorization: str | None):
        if authorization != f"Bearer {TOKEN}":
            return JSONResponse(status_code=401, content={"error": "unauthorized"})
        rows = DATA[name]
        if state["schema_change"] and name == "/purchase-orders":
            rows = [{("quantity" if k == "qty" else k): v for k, v in r.items()} for r in rows]   # the changed supplier feed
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
        return {"items": rows[start:nxt], "next_cursor": f"c{nxt}" if nxt < len(rows) else None}

    @app.get("/health")
    def health():
        return {"status": "ok", "as_of": seed.AS_OF}

    @app.get("/items")
    def list_items(cursor: str | None = None, limit: int = PAGE_SIZE, authorization: str | None = Header(default=None)):
        return page("/items", cursor, limit, authorization)

    @app.get("/purchase-orders")
    def list_purchase_orders(cursor: str | None = None, limit: int = PAGE_SIZE, authorization: str | None = Header(default=None)):
        return page("/purchase-orders", cursor, limit, authorization)

    @app.get("/inventory-snapshots")
    def list_snapshots(cursor: str | None = None, limit: int = PAGE_SIZE, authorization: str | None = Header(default=None)):
        return page("/inventory-snapshots", cursor, limit, authorization)

    @app.post("/purchase-orders")
    def refuse_a_purchase():
        raise HTTPException(status_code=405, detail="read_only", headers={"Allow": "GET"})

    @app.post("/_lab/reset")
    def reset():
        state.update(rate_limit_armed=False, schema_change=False)
        return {"status": "reset"}

    @app.post("/_lab/fault")
    def fault(body: dict):
        name = body.get("fault")
        if name not in ("rate_limit", "schema_change", "off"):
            raise HTTPException(status_code=400, detail="this mock supports rate_limit, schema_change and off")
        state.update(rate_limit_armed=name == "rate_limit", schema_change=name == "schema_change")
        return {"status": "ok", "fault": name}

    return app


app = create_app()
