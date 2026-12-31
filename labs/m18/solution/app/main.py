"""The ticket page. Run it from the repository root with: uvicorn app.main:app --port 8600"""
from __future__ import annotations

import re
import time
from html import escape
from contextlib import asynccontextmanager, nullcontext
from datetime import datetime, timezone
from urllib.parse import parse_qs

import psycopg
from fastapi import BackgroundTasks, Depends, FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse

from .actions import api, audit
from .adoption import layout as adoption_layout
from .ai import assist, switches
from .ai.adapter import ModelClient
from .ai.egress import Egress
from .authz import gate, rules, tenants
from .clients.ticketing import SourceUnavailable, TicketingClient, TicketNotFound
from .connector.source import TicketSource
from .connector.store import connect
from .errors import AppError
from .evidence import items, store
from .identity import Actor, current_actor
from .incident import age as incident_age
from .incident import rules as incident_rules
from .logs import JsonLog, correlation_id
from .observe import tracing
from .observe.meter import Meters
from .release import rules as release_rules
from .release import shadow as release_shadow
from .release import state as release_state
from .settings import Settings
from .templating import Raw, render

TICKET_ID = re.compile(r"^TKT-\d{5}$")
MAX_NOTE = 2000
DRAFT_OUTCOMES = ("accepted", "edited", "rejected")
WHY = {"authority": "the stronger authority wins", "date": "same authority, newer effective date"}


def page(request: Request, title: str, body: str, status: int = 200) -> HTMLResponse:
    actor = getattr(request.state, "actor", None)
    who = {"user": actor.user, "role": actor.role, "tenant": actor.tenant} if actor else {"user": "nobody", "role": "-", "tenant": "-"}
    return HTMLResponse(render("page", title=title, body=Raw(body), **who), status_code=status)


def now_utc() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def check(request: Request, actor: Actor, action: str, ticket_id: str | None = None, customer_id: str | None = None) -> None:
    """Module 14: ask the gate before the page reads or writes anything. Raises AppError; the gate records a refusal."""
    with tracing.db("authz.check"):  # module 16: the time the access list takes is one span
        try:
            conn = request.app.state.connect()
        except psycopg.Error:
            raise AppError(502, "source_unavailable", "the access list could not be read, so nothing was allowed")
        try:
            if ticket_id is None:
                gate.authorize_user(conn, actor, action, request.state.correlation_id)
            else:
                gate.authorize(conn, actor, action, ticket_id, customer_id, request.state.correlation_id)
        finally:
            conn.close()


def release_mode(request: Request, actor: Actor) -> tuple[str, str]:
    """Module 15: what this request does with the new version, and the stage it was decided in.

    Without RELEASE_CONTROL the page behaves as it did before module 15 (everyone is shown the assist). With it, the stage in the
    database decides, through release.rules.exposure. If the stage cannot be read the new version stays off: the current page
    (the evidence panel) is what a person gets when the switch cannot be read.
    """
    if not request.app.state.cfg.release_control:
        return "show", "general"
    try:
        conn = request.app.state.connect()
        try:
            ctl = release_state.control(conn)
        finally:
            conn.close()
    except psycopg.Error:
        return "none", "unreadable"
    if not ctl.present:
        return "none", "unreadable"
    return release_rules.exposure(ctl.stage, actor.user, ctl.cohort), ctl.stage


def evidence_section(request: Request, ticket_id: str) -> tuple[str, str]:
    """The evidence panel and the note box for one ticket, as two strings. Leaves what it found in request.state.found for the assist."""
    request.state.found = None
    try:
        with tracing.db("evidence.gather"):  # module 16: one span for the evidence read, the usage event and the audit record
            conn = request.app.state.connect()
            try:
                fetched_at = now_utc()
                found = items.gather(conn, ticket_id, fetched_at, rules.audiences(request.state.actor))
                note = store.get_note(conn, ticket_id)
                if found.ticket:
                    store.record_event(conn, ticket_id, request.state.actor.user, "exposed", found.ticket["category"])
                audit.record(conn, request.state.actor, "read_ticket", ticket_id, "allowed",
                             evidence_ids=[i["id"] for i in found.items], correlation_id=request.state.correlation_id)
            finally:
                conn.close()
    except psycopg.Error:  # the database is out: the page still works, and says what to do by hand
        return render("evidence_unavailable", reason="the database is not reachable", link=items.LINKS["ticketing"].format(ref=ticket_id)), ""
    request.state.found = found
    cards = "".join(render("evidence_item", **items.display(i)) for i in found.items)
    gaps = "".join(render("evidence_gap", message=g) for g in found.gaps)
    panel = render("evidence_panel", items=Raw(cards), gaps=Raw(gaps), fetched_at=fetched_at)
    saved = "No note saved yet."
    if note:
        saved = f"Last saved by {note['updated_by']} at {note['updated_at'].astimezone(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')}"
    return panel, render("note_form", ticket_id=ticket_id, body=note["body"] if note else "", saved=saved)


def _name(item: dict) -> str:
    version = f" v{item['version']}" if item["version"] else ""
    return f"{item['id']} ({item['ref']}{version}, {item['authority']}, {item['effective_date']})"


def assist_section(request: Request, stage: str | None = None) -> str:
    """The classification and the draft, or the reason a person must decide. Empty when there is no evidence to work from."""
    found = getattr(request.state, "found", None)
    if found is None or found.ticket is None:
        return ""
    try:
        conn = request.app.state.connect()
        try:
            started = time.perf_counter()
            cfg = request.app.state.cfg
            now_on = switches.read(conn, cfg)
            limit = cfg.stale_copy_limit_minutes  # module 17: with a limit, a draft is offered only from a copy that is not older
            copy_age = incident_age.copy_minutes(conn, found.ticket["ticket_id"]) if limit is not None else None
            seen = {"fde.ticket_id": found.ticket["ticket_id"], "fde.category": found.ticket["category"]}
            if copy_age is not None:
                seen["fde.copy_age_minutes"] = copy_age
            if limit is not None and now_on.off_reason() is None and not incident_rules.may_draft(copy_age, limit):
                with tracing.span("assist", "api", attributes={**seen, "fde.draft.blocked": True, "fde.ai.decision": "none", "fde.ai.reason": "stale_copy"}):
                    pass
                request.app.state.meters.abstentions.add(1)
                return render("assist_stale", minutes="unknown" if copy_age is None else copy_age, limit=limit)
            with tracing.span("assist", "api", attributes=seen):
                a = assist.run(found.ticket, found.items, request.app.state.model, now_on,
                               request.state.correlation_id)  # module 16: the two model calls are spans inside this one
                tracing.annotate({"fde.ai.decision": a.decision or "none", "fde.ai.reason": a.reason, "fde.ai.calls": len(a.calls),
                                  "fde.ai.cost_units": a.cost_units})
            elapsed = round((time.perf_counter() - started) * 1000)
            meters = request.app.state.meters
            meters.spend.add(a.cost_units)
            if a.decision != "draft":
                meters.abstentions.add(1)
            if stage is not None:  # module 15: a shown run is kept beside the hidden ones, so the trigger sees both
                release_state.record_run(conn, mode="served", stage=stage, ticket_id=found.ticket["ticket_id"], actor=request.state.actor.user,
                                         correlation_id=request.state.correlation_id, elapsed_ms=elapsed, **release_state.run_fields(a))
            if a.decision == "draft":
                store.record_event(conn, found.ticket["ticket_id"], request.state.actor.user, "draft_offered", found.ticket["category"])
        finally:
            conn.close()
    except psycopg.Error:
        return ""
    classification = ""
    if a.classification:
        c = a.classification
        classification = render("assist_classification", category=c.category, confidence=f"{c.confidence:.2f}",
                                evidence=", ".join(c.evidence) or "nothing")
    if a.decision == "draft":
        links = ", ".join(f'<a href="#{escape(c)}">{escape(c)}</a>' for c in a.draft.citations)
        outcome = render("assist_draft", body=a.draft.body, citations=Raw(links), ticket_id=found.ticket["ticket_id"])
    elif a.decision == "escalate":
        outcome = render("assist_route", message=a.message)
    else:
        outcome = render("assist_none", message=a.message)
    aside = "".join(render("assist_set_aside", loser=_name(s["item"]), winner=_name(s["winner"]), why=WHY[s["why"]]) for s in a.ruling.set_aside)
    return render("assist", source=a.source, calls=len(a.calls), cost_units=a.cost_units, classification=Raw(classification),
                  outcome=Raw(outcome), set_aside=Raw(f"<ul>\n{aside}</ul>" if aside else ""))


def create_app(settings: Settings | None = None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        cfg = settings or Settings.from_env()  # stops here with a KeyError when a required variable is missing
        app.state.cfg = cfg
        tracing.configure(cfg.trace_file, "ticket-page")  # module 16: no trace file means no spans, and drops a provider an earlier app left
        app.state.meters = Meters()
        app.state.log = JsonLog(cfg.log_file)
        app.state.connect = lambda: connect(cfg.db_dsn)  # one new database connection per use (module 9)
        app.state.tickets = TicketingClient(cfg.ticketing_base_url, cfg.ticketing_api_token, cfg.request_timeout, app.state.log)
        app.state.model = ModelClient(cfg.model_base_url, cfg.model_api_key, cfg.model_name, cfg.model_timeout, app.state.log, egress=Egress(cfg))  # modules 10 and 13
        app.state.source = TicketSource(cfg, app.state.log)  # module 11: the connector, for the note action
        yield
        tracing.configure(None, "ticket-page")
        app.state.meters.shutdown()

    app = FastAPI(title="Support ticket page (synthetic data)", lifespan=lifespan)

    @app.middleware("http")
    async def correlate(request: Request, call_next):
        cid = request.state.correlation_id = correlation_id(request.headers.get("X-Correlation-ID"))
        log: JsonLog = request.app.state.log
        log.write("request_received", correlation_id=cid, method=request.method, path=request.url.path)
        start = time.perf_counter()
        traced = not request.url.path.startswith(("/health", "/_lab/"))  # module 16: a health check or a metrics read is not a user's request
        token = tracing.bind(cid)
        try:
            target = tracing.template(request.url.path, "{ticket_id}")
            with (tracing.span(f"{request.method} {target}", "api", "server", {"http.request.method": request.method, "http.route": target},
                               context=tracing.extract(request.headers)) if traced else nullcontext()) as sp:
                response = await call_next(request)
                if sp is not None:
                    actor = getattr(request.state, "actor", None)
                    tracing.annotate({"http.response.status_code": response.status_code, "enduser.id": actor.user if actor else None})
                    if response.status_code >= 500:
                        tracing.fail()
        finally:
            tracing.unbind(token)
        if traced:
            request.app.state.meters.requests.add(1, {"status_class": f"{response.status_code // 100}xx"})
            request.app.state.meters.duration.record((time.perf_counter() - start) * 1000)
        response.headers["X-Correlation-ID"] = cid
        actor = getattr(request.state, "actor", None)
        log.write("request_done", correlation_id=cid, method=request.method, path=request.url.path, status=response.status_code,
                  duration_ms=round((time.perf_counter() - start) * 1000, 1),
                  actor=actor.user if actor else None, tenant=actor.tenant if actor else None)
        return response

    @app.exception_handler(AppError)
    async def show_error(request: Request, e: AppError):
        if request.url.path.startswith("/api/"):  # the REST routes answer in JSON (module 11)
            return JSONResponse({"error": {"code": e.code, "message": e.message}}, status_code=e.status)
        return page(request, e.code, render("error", status=e.status, code=e.code, message=e.message), e.status)

    app.include_router(api.router)

    @app.get("/health")
    def health(request: Request):
        """Is the page up? Since module 17 it can also ask how old the oldest saved copy is (HEALTH_CHECKS_DATA=on); by default it does not."""
        if request.app.state.cfg.health_checks_data:
            return incident_age.health_body(request.app.state.connect, request.app.state.cfg.stale_copy_limit_minutes)
        return {"status": "ok", "service": "app"}

    @app.get("/_lab/metrics")
    def metrics(request: Request):
        """Module 16 (optional section): the counters and the histogram held in this page's memory. They start from zero at every start."""
        return {"metrics": request.app.state.meters.snapshot()}

    @app.get("/", response_class=HTMLResponse)
    def index(request: Request, actor: Actor = Depends(current_actor)):
        check(request, actor, "list_tickets")
        try:
            found = request.app.state.tickets.list_tickets(request.state.correlation_id, limit=50)
        except SourceUnavailable as e:
            raise AppError(502, "source_unavailable", str(e))
        mine = [t for t in found["items"] if rules.refusal(actor, tenants.of(t["customer"]), False) is None][:20]  # module 14: only this tenant's tickets
        items = "".join(render("index_item", **{k: t[k] for k in ("id", "subject", "status")}) for t in mine)
        return page(request, "Tickets", render("index", items=Raw(items)))

    @app.get("/tickets/{ticket_id}", response_class=HTMLResponse)
    def ticket_page(ticket_id: str, request: Request, background: BackgroundTasks, actor: Actor = Depends(current_actor)):
        if not TICKET_ID.match(ticket_id):
            raise AppError(404, "not_found", f"{ticket_id} is not a ticket id")
        try:
            t = request.app.state.tickets.get_ticket(ticket_id, request.state.correlation_id)
        except TicketNotFound:
            raise AppError(404, "not_found", f"no ticket {ticket_id}")
        except SourceUnavailable as e:
            raise AppError(502, "source_unavailable", str(e))
        check(request, actor, "read_ticket", t["id"], t["customer"])  # module 14: before the page shows or fetches anything else
        rows = "".join(render("event_row", **e) for e in t["events"])
        body = render("ticket", rows=Raw(rows), **{k: t[k] for k in ("id", "subject", "customer", "category", "status", "created_at", "modified_at")})
        evidence, note_box = evidence_section(request, t["id"])
        mode, stage = release_mode(request, actor)  # module 15: none, shadow or show
        if mode == "shadow":  # runs after the page is sent, and nothing in it can reach the page
            background.add_task(release_shadow.run_shadow, request.app, request.state.found, actor.user, request.state.correlation_id, stage)
        shown = assist_section(request, stage if request.app.state.cfg.release_control else None) if mode == "show" else ""
        # module 18: the four blocks are joined in the order the setting ASSIST_PLACEMENT names (the default is the page as it was)
        blocks = {"ticket": body, "evidence": evidence, "note": note_box, "assist": shown}
        return page(request, t["id"], adoption_layout.compose(request.app.state.cfg.assist_placement, blocks))

    @app.post("/tickets/{ticket_id}/note")
    async def save_note(ticket_id: str, request: Request, actor: Actor = Depends(current_actor)):
        """Save the analyst's internal note in our own database. Sending a note to the ticketing system is the action in app/actions/."""
        if not TICKET_ID.match(ticket_id):
            raise AppError(404, "not_found", f"{ticket_id} is not a ticket id")
        text = parse_qs((await request.body()).decode("utf-8")).get("body", [""])[0]
        if len(text) > MAX_NOTE:
            raise AppError(400, "invalid_argument", f"a note can have at most {MAX_NOTE} characters")
        try:
            conn = request.app.state.connect()
            try:
                t = store.ticket(conn, ticket_id)
                gate.authorize(conn, actor, "save_note", ticket_id, t["customer_id"] if t else None, request.state.correlation_id)
                store.save_note(conn, ticket_id, text, actor.user, actor.tenant)
                store.record_event(conn, ticket_id, actor.user, "used", t["category"])
            finally:
                conn.close()
        except psycopg.Error:
            raise AppError(502, "source_unavailable", "the database is not reachable, so the note was not saved")
        return RedirectResponse(f"/tickets/{ticket_id}", status_code=303)

    @app.post("/tickets/{ticket_id}/draft")
    async def draft_outcome(ticket_id: str, request: Request, actor: Actor = Depends(current_actor)):
        """Record what the analyst did with the draft: accepted, edited or rejected. Later modules count these."""
        if not TICKET_ID.match(ticket_id):
            raise AppError(404, "not_found", f"{ticket_id} is not a ticket id")
        outcome = parse_qs((await request.body()).decode("utf-8")).get("outcome", [""])[0]
        if outcome not in DRAFT_OUTCOMES:
            raise AppError(400, "invalid_argument", "outcome must be one of: " + ", ".join(DRAFT_OUTCOMES))
        try:
            with tracing.db("usage.record_outcome"):
                conn = request.app.state.connect()
                try:
                    t = store.ticket(conn, ticket_id)
                    gate.authorize(conn, actor, "draft_outcome", ticket_id, t["customer_id"] if t else None, request.state.correlation_id)
                    store.record_event(conn, ticket_id, actor.user, f"draft_{outcome}", t["category"])
                finally:
                    conn.close()
            tracing.annotate({"fde.draft.outcome": outcome, "fde.ticket_id": ticket_id, "fde.category": t["category"] if t else None})
            request.app.state.meters.outcomes.add(1, {"outcome": outcome})
        except psycopg.Error:
            raise AppError(502, "source_unavailable", "the database is not reachable, so the outcome was not recorded")
        return RedirectResponse(f"/tickets/{ticket_id}", status_code=303)

    return app


app = create_app()
