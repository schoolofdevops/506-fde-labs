"""The ticket page. Run it from the repository root with: uvicorn app.main:app --port 8600"""
from __future__ import annotations

import re
import time
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, Request
from fastapi.responses import HTMLResponse

from .clients.ticketing import SourceUnavailable, TicketingClient, TicketNotFound
from .connector.store import connect
from .errors import AppError
from .identity import Actor, current_actor
from .logs import JsonLog, correlation_id
from .settings import Settings
from .templating import Raw, render

TICKET_ID = re.compile(r"^TKT-\d{5}$")


def page(request: Request, title: str, body: str, status: int = 200) -> HTMLResponse:
    actor = getattr(request.state, "actor", None)
    who = {"user": actor.user, "role": actor.role, "tenant": actor.tenant} if actor else {"user": "nobody", "role": "-", "tenant": "-"}
    return HTMLResponse(render("page", title=title, body=Raw(body), **who), status_code=status)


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
        return page(request, t["id"], body)

    return app


app = create_app()
