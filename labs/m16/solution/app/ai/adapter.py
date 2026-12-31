"""The only code that calls a model. Everything else in the app asks through ModelClient.complete(task, payload).

The endpoint speaks the chat completions format that most model providers and local runners accept:
POST <base>/chat/completions with a list of messages. The lab endpoint on port 8613 answers from recordings, so the
same input gives the same answer on every machine. A recording is found by a key: the SHA-256 of the task name and
the payload written as canonical JSON (sorted keys, no spaces).

A result says where it came from: `recording` (the lab endpoint), `live` (a real model) or `fallback` (no answer:
a switch is off, the endpoint is down, or there is no recording). The caller must handle `fallback`.
"""
from __future__ import annotations

import hashlib
import json
import time
from dataclasses import dataclass

import httpx

from ..logs import JsonLog
from ..observe import tracing

TASKS = ("classify_ticket", "draft_reply", "choose_lookup")
CATEGORIES = ("data_export", "login_access", "billing", "integrations", "how_to", "bug_report")

INSTRUCTIONS = {
    "classify_ticket": (
        "You sort one support ticket. The user message is JSON with the ticket and the evidence found for it. "
        "Answer with one JSON object and nothing else: category (one of the given categories), confidence (a number "
        "from 0 to 1), decision (draft when the evidence is enough to answer, escalate when a person must decide) "
        "and evidence (the ids of the evidence items you relied on)."),
    "draft_reply": (
        "You draft a reply to one support ticket for an analyst to review. The user message is JSON with the ticket "
        "and the evidence. Use only that evidence. Answer with one JSON object and nothing else: body (the reply, "
        "with the id of the evidence item in square brackets after each claim) and citations (the list of ids you used)."),
    "choose_lookup": (
        "You choose the next lookup for one support ticket. The user message is JSON with the ticket, the tools you "
        "may use and what earlier lookups found. Answer with one JSON object and nothing else: tool (the name of one "
        "tool, or done when you have enough to answer) and arguments (the arguments for that tool)."),
}

# What we ask the endpoint to return. Asking is not a guarantee: schema.py still checks every answer.
SCHEMAS = {
    "classify_ticket": {
        "type": "object", "additionalProperties": False, "required": ["category", "confidence", "decision", "evidence"],
        "properties": {"category": {"type": "string", "enum": list(CATEGORIES)}, "confidence": {"type": "number"},
                       "decision": {"type": "string", "enum": ["draft", "escalate"]},
                       "evidence": {"type": "array", "items": {"type": "string"}}}},
    "draft_reply": {
        "type": "object", "additionalProperties": False, "required": ["body", "citations"],
        "properties": {"body": {"type": "string"}, "citations": {"type": "array", "items": {"type": "string"}}}},
    "choose_lookup": {
        "type": "object", "additionalProperties": False, "required": ["tool", "arguments"],
        "properties": {"tool": {"type": "string"},
                       "arguments": {"type": "object", "additionalProperties": False, "required": ["ticket_id"],
                                     "properties": {"ticket_id": {"type": "string"}}}}},
}


@dataclass(frozen=True)
class ModelResult:
    output: str | None   # the text the model returned, or None for a fallback
    source: str          # recording, live or fallback
    model: str
    latency_ms: int
    cost_units: int      # tokens in plus tokens out, as the endpoint counted them
    reason: str = ""     # for a fallback: why there is no answer


def canonical(payload: dict) -> str:
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def recording_key(task: str, payload: dict) -> str:
    return hashlib.sha256((task + "\n" + canonical(payload)).encode("utf-8")).hexdigest()


def fallback(reason: str) -> ModelResult:
    return ModelResult(None, "fallback", "none", 0, 0, reason)


class ModelClient:
    def __init__(self, base_url: str, api_key: str, model: str, timeout: float, log: JsonLog | None = None, egress=None):
        self._http = httpx.Client(base_url=base_url.rstrip("/"), headers={"Authorization": f"Bearer {api_key}"}, timeout=timeout)
        self._model, self._log = model, log
        self._base_url, self._egress = base_url, egress   # module 13: egress.refusal(url) says whether a call may go

    def complete(self, task: str, payload: dict, correlation_id: str = "") -> ModelResult:
        if task not in TASKS:
            raise ValueError(f"unknown task {task!r}")
        if self._egress is not None:  # module 13: ask before every call, not once at start-up
            why = self._egress.refusal(self._base_url)
            if why:
                return fallback(why)
        body = {"model": self._model, "temperature": 0, "metadata": {"task": task},
                "messages": [{"role": "system", "content": INSTRUCTIONS[task]}, {"role": "user", "content": canonical(payload)}]}
        if task in SCHEMAS:
            body["response_format"] = {"type": "json_schema", "json_schema": {"name": task, "strict": True, "schema": SCHEMAS[task]}}
        start = time.perf_counter()
        with tracing.span(f"model {task}", "model", "client", {"http.request.method": "POST", "fde.task": task}):  # module 16
            result = self._call(body, correlation_id)
            tracing.annotate({"fde.model.source": result.source, "fde.model.cost_units": result.cost_units,
                              "fde.model.latency_ms": result.latency_ms, "fde.model.fallback": result.source == "fallback"})
            if result.source == "fallback":
                tracing.fail()
        if self._log is not None:
            self._log.write("model_call", correlation_id=correlation_id, task=task, source=result.source, model=result.model,
                            latency_ms=result.latency_ms, cost_units=result.cost_units, reason=result.reason,
                            duration_ms=round((time.perf_counter() - start) * 1000, 1))
        return result

    def _call(self, body: dict, correlation_id: str) -> ModelResult:
        start = time.perf_counter()
        try:
            r = self._http.post("/chat/completions", json=body, headers=tracing.inject_headers({"X-Correlation-ID": correlation_id}))
        except httpx.HTTPError as e:
            return fallback(f"the model endpoint did not answer ({type(e).__name__})")
        if r.status_code == 404 and "recording_missing" in r.text:
            return fallback("there is no recording for this input")
        if r.status_code != 200:
            return fallback(f"the model endpoint answered {r.status_code}")
        try:
            data = r.json()
            text = data["choices"][0]["message"]["content"]
        except (ValueError, KeyError, IndexError, TypeError):
            return fallback("the model endpoint sent an answer the adapter could not read")
        lab = data.get("lab") or {}
        usage = data.get("usage") or {}
        recorded = lab.get("source") == "recording"
        latency = int(lab["latency_ms"]) if recorded and "latency_ms" in lab else round((time.perf_counter() - start) * 1000)
        return ModelResult(text, "recording" if recorded else "live", str(data.get("model", self._model)), latency,
                           int(usage.get("total_tokens") or 0))
