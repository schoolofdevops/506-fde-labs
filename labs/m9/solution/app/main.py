"""The ticket page. Run it from the repository root with: uvicorn app.main:app --port 8600"""
from __future__ import annotations

import re
import time
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from urllib.parse import parse_qs

import psycopg
from fastapi import Depends, FastAPI, Request
from fastapi.responses import HTMLResponse, RedirectResponse

from .clients.ticketing import SourceUnavailable, TicketingClient, TicketNotFound
from .connector.store import connect
from .errors import AppError
from .evidence import items, store
from .identity import Actor, current_actor
from .logs import JsonLog, correlation_id
from .settings import Settings
from .templating import Raw, render

TICKET_ID = re.compile(r"^TKT-\d{5}$")
MAX_NOTE = 2000


def page(request: Request, title: str, body: str, status: int = 200) -> HTMLResponse:
    actor = getattr(request.state, "actor", None)
    who = {"user": actor.user, "role": actor.role, "tenant": actor.tenant} if actor else {"user": "nobody", "role": "-", "tenant": "-"}
    return HTMLResponse(render("page", title=title, body=Raw(body), **who), status_code=status)


def now_utc() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def evidence_section(request: Request, ticket_id: str) -> str:
    """The evidence panel and the note box for one ticket."""
    try:
        conn = request.app.state.connect()
        try:
            fetched_at = now_utc()
            found = items.gather(conn, ticket_id, fetched_at)
            note = store.get_note(conn, ticket_id)
            if found.ticket:
                store.record_event(conn, ticket_id, request.state.actor.user, "exposed", found.ticket["category"])
        finally:
            conn.close()
    except psycopg.Error:  # the database is out: the page still works, and says what to do by hand
        return render("evidence_unavailable", reason="the database is not reachable", link=items.LINKS["ticketing"].format(ref=ticket_id))
    cards = "".join(render("evidence_item", **items.display(i)) for i in found.items)
    gaps = "".join(render("evidence_gap", message=g) for g in found.gaps)
    panel = render("evidence_panel", items=Raw(cards), gaps=Raw(gaps), fetched_at=fetched_at)
    saved = "No note saved yet."
    if note:
        saved = f"Last saved by {note['updated_by']} at {note['updated_at'].astimezone(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')}"
    return panel + render("note_form", ticket_id=ticket_id, body=note["body"] if note else "", saved=saved)


def create_app(settings: Settings | None = None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        cfg = settings or Settings.from_env()  # stops here with a KeyError when a required variable is missing
        app.state.log = JsonLog(cfg.log_file)
        app.state.connect = lambda: connect(cfg.db_dsn)  # one new database connection per use (module 9)
        app.state.tickets = TicketingClient(cfg.ticketing_base_url, cfg.ticketing_api_token, cfg.request_timeout, app.state.log)
        yield

    app = FastAPI(title="Support ticket page (synthetic data)", lifespan=lifespan)

    @app.middleware("http")
    async def correlate(request: Request, call_next):
        cid = request.state.correlation_id = correlation_id(request.headers.get("X-Correlation-ID"))
        log: JsonLog = request.app.state.log
        log.write("request_received", correlation_id=cid, method=request.method, path=request.url.path)
        start = time.perf_counter()
        response = await call_next(request)
        response.headers["X-Correlation-ID"] = cid
        actor = getattr(request.state, "actor", None)
        log.write("request_done", correlation_id=cid, method=request.method, path=request.url.path, status=response.status_code,
                  duration_ms=round((time.perf_counter() - start) * 1000, 1),
                  actor=actor.user if actor else None, tenant=actor.tenant if actor else None)
        return response

    @app.exception_handler(AppError)
    async def show_error(request: Request, e: AppError):
        return page(request, e.code, render("error", status=e.status, code=e.code, message=e.message), e.status)

    @app.get("/health")
    def health():
        return {"status": "ok", "service": "app"}

    @app.get("/", response_class=HTMLResponse)
    def index(request: Request, actor: Actor = Depends(current_actor)):
        try:
            found = request.app.state.tickets.list_tickets(request.state.correlation_id)
        except SourceUnavailable as e:
            raise AppError(502, "source_unavailable", str(e))
        items = "".join(render("index_item", **{k: t[k] for k in ("id", "subject", "status")}) for t in found["items"])
        return page(request, "Tickets", render("index", items=Raw(items)))

    @app.get("/tickets/{ticket_id}", response_class=HTMLResponse)
    def ticket_page(ticket_id: str, request: Request, actor: Actor = Depends(current_actor)):
        if not TICKET_ID.match(ticket_id):
            raise AppError(404, "not_found", f"{ticket_id} is not a ticket id")
        try:
            t = request.app.state.tickets.get_ticket(ticket_id, request.state.correlation_id)
        except TicketNotFound:
            raise AppError(404, "not_found", f"no ticket {ticket_id}")
        except SourceUnavailable as e:
            raise AppError(502, "source_unavailable", str(e))
        rows = "".join(render("event_row", **e) for e in t["events"])
        body = render("ticket", rows=Raw(rows), **{k: t[k] for k in ("id", "subject", "customer", "category", "status", "created_at", "modified_at")})
        return page(request, t["id"], body + evidence_section(request, t["id"]))

    @app.post("/tickets/{ticket_id}/note")
    async def save_note(ticket_id: str, request: Request, actor: Actor = Depends(current_actor)):
        """Save the analyst's internal note (in our own database; writing back to the ticketing system comes in module 11)."""
        if not TICKET_ID.match(ticket_id):
            raise AppError(404, "not_found", f"{ticket_id} is not a ticket id")
        text = parse_qs((await request.body()).decode("utf-8")).get("body", [""])[0]
        if len(text) > MAX_NOTE:
            raise AppError(400, "invalid_argument", f"a note can have at most {MAX_NOTE} characters")
        try:
            conn = request.app.state.connect()
            try:
                t = store.ticket(conn, ticket_id)
                if t is None:
                    raise AppError(404, "not_found", f"{ticket_id} is not in the synced store")
                store.save_note(conn, ticket_id, text, actor.user, actor.tenant)
                store.record_event(conn, ticket_id, actor.user, "used", t["category"])
            finally:
                conn.close()
        except psycopg.Error:
            raise AppError(502, "source_unavailable", "the database is not reachable, so the note was not saved")
        return RedirectResponse(f"/tickets/{ticket_id}", status_code=303)

    return app


app = create_app()
