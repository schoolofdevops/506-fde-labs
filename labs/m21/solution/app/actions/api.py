"""The REST interface to the tools and the note action. Every route hands the work to a Session (service.py).

GET  /api/tools                         the read tools: name, description, arguments
POST /api/tools/{name}                  run one read tool; the body is its arguments as JSON
POST /api/approvals                     ask for an approval of a note: {"ticket_id", "body"}
GET  /api/approvals?ticket_id=          the approvals, with their status as of now
POST /api/approvals/{id}/approve        a support lead says yes
POST /api/actions/add_note              {"ticket_id", "body", "approval_id", "evidence_ids"} with the header Idempotency-Key
GET  /api/audit?ticket_id=              the audit records

An error is JSON: {"error": {"code", "message"}} with the status of the AppError.
"""
from __future__ import annotations

import json

import psycopg
from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse

from ..errors import AppError
from ..identity import Actor, current_actor
from . import tools
from .service import Session

router = APIRouter(prefix="/api")


async def body_of(request: Request) -> dict:
    try:
        data = json.loads((await request.body()) or b"{}")
    except ValueError:
        raise AppError(400, "invalid_argument", "the request body is not JSON")
    if not isinstance(data, dict):
        raise AppError(400, "invalid_argument", "the request body must be a JSON object")
    return data


def run(request: Request, actor: Actor, work, status: int = 200):
    """Open a Session for this request, run `work(session)`, and answer with JSON."""
    state = request.app.state
    try:
        conn = state.connect()
    except psycopg.Error:
        raise AppError(502, "source_unavailable", "the database is not reachable")
    try:
        result = work(Session(conn, state.source, actor, state.cfg, state.log, request.state.correlation_id))
    except psycopg.Error:
        raise AppError(502, "source_unavailable", "the database is not reachable")
    finally:
        conn.close()
    if callable(status):
        status = status(result)
    return JSONResponse(result, status_code=status)


@router.get("/tools")
def list_tools(request: Request, actor: Actor = Depends(current_actor)):
    return JSONResponse({"tools": tools.described()})  # the list is fixed in code: no database is needed to read it


@router.post("/tools/{name}")
async def call_tool(name: str, request: Request, actor: Actor = Depends(current_actor)):
    arguments = await body_of(request)
    return run(request, actor, lambda s: {"tool": name, "items": s.call_tool(name, arguments)})


@router.post("/approvals")
async def request_approval(request: Request, actor: Actor = Depends(current_actor)):
    data = await body_of(request)
    return run(request, actor, lambda s: s.request_approval(data.get("ticket_id"), data.get("body")), 201)


@router.get("/approvals")
def list_approvals(request: Request, ticket_id: str | None = None, actor: Actor = Depends(current_actor)):
    return run(request, actor, lambda s: {"items": s.approvals(ticket_id)})


@router.post("/approvals/{approval_id}/approve")
def approve(approval_id: str, request: Request, actor: Actor = Depends(current_actor)):
    return run(request, actor, lambda s: s.approve(approval_id))


@router.post("/actions/add_note")
async def add_note(request: Request, actor: Actor = Depends(current_actor)):
    data = await body_of(request)
    key = request.headers.get("Idempotency-Key")
    return run(request, actor, lambda s: s.add_note(data.get("ticket_id"), data.get("body"), data.get("approval_id"), key,
                                                    data.get("evidence_ids") or []),
               lambda result: 200 if result["replayed"] else 201)


@router.get("/audit")
def audit_rows(request: Request, ticket_id: str | None = None, actor: Actor = Depends(current_actor)):
    return run(request, actor, lambda s: {"items": s.audit(ticket_id)})
