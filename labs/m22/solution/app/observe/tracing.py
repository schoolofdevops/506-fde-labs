"""Spans for the ticket page, the connector and the command line tools (module 16).

One span is one timed step of a request. Every span gets the correlation id of the request (the same id module 7 put in the
logs), and the spans of one request are joined by one trace id that travels in the `traceparent` header.

The spans are written, one JSON line each, to the file in TRACE_FILE (default var/traces.jsonl). Nothing is sent anywhere.

What may be written is decided in one place, `scrub`: only the attribute names in ALLOWED are kept, a header value is never an
attribute, and a long or multi-line text is dropped. A new attribute is therefore a one-line change that a reviewer sees.

The provider is held here, not set as the process-wide default, so a test (or a second `configure`) can replace it. With no
provider configured every helper does nothing, so code that is traced costs almost nothing when tracing is off.
"""
from __future__ import annotations

import contextvars
import json
import re
import threading
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

from opentelemetry import propagate, trace
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import SpanProcessor, TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor, SpanExporter, SpanExportResult
from opentelemetry.trace import SpanKind, Status, StatusCode, format_span_id, format_trace_id

BOUNDARIES = ("browser", "api", "connector", "database", "model")
ALLOWED = frozenset({
    "correlation_id", "fde.boundary",
    "http.request.method", "http.route", "http.response.status_code", "url.template", "server.address", "server.port",
    "enduser.id", "fde.ticket_id", "fde.category",
    "db.system.name", "db.operation.name",
    "fde.task", "fde.model.source", "fde.model.cost_units", "fde.model.latency_ms", "fde.model.fallback",
    "fde.ai.decision", "fde.ai.reason", "fde.ai.calls", "fde.ai.cost_units",
    "fde.draft.outcome", "fde.sync.mode", "fde.sync.records", "fde.sync.stored",
    "fde.copy_age_minutes", "fde.draft.blocked",  # module 17
})
MAX_TEXT = 80
KINDS = {"internal": SpanKind.INTERNAL, "server": SpanKind.SERVER, "client": SpanKind.CLIENT}
ID_IN_PATH = re.compile(r"TKT-\d{5}")

_CID: contextvars.ContextVar[str] = contextvars.ContextVar("fde_correlation_id", default="")
_provider: TracerProvider | None = None
_lock = threading.Lock()


def template(path: str, placeholder: str = "{id}") -> str:
    """A path with the ticket id replaced, so every ticket has the same span name."""
    return ID_IN_PATH.sub(placeholder, path)


def scrub(attributes) -> dict:
    """The attributes that may be written. Unknown names, header-like values and long or multi-line text are left out."""
    kept = {}
    for name, value in (attributes or {}).items():
        if name not in ALLOWED or value is None:
            continue
        if isinstance(value, (bool, int, float)):
            kept[name] = value
        elif isinstance(value, str) and len(value) <= MAX_TEXT and "\n" not in value and not value.lower().startswith(("bearer ", "basic ")):
            kept[name] = value
    return kept


def _iso(ns: int) -> str:
    return datetime.fromtimestamp(ns / 1e9, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


def record(span) -> dict:
    """One finished span as the line that is written. Reads only the fields a ReadableSpan documents."""
    attrs = scrub(span.attributes)
    start, end = span.start_time or 0, span.end_time or span.start_time or 0
    code = span.status.status_code
    return {
        "trace_id": format_trace_id(span.context.trace_id),
        "span_id": format_span_id(span.context.span_id),
        "parent_id": format_span_id(span.parent.span_id) if span.parent is not None else None,
        "name": span.name,
        "service": span.resource.attributes.get("service.name", "unknown"),
        "boundary": attrs.get("fde.boundary", "internal"),
        "correlation_id": attrs.get("correlation_id", ""),
        "start": _iso(start),
        "start_us": start // 1000,
        "duration_ms": round((end - start) / 1e6, 1),
        "status": "error" if code == StatusCode.ERROR else ("ok" if code == StatusCode.OK else "unset"),
        "attrs": attrs,
    }


class JsonlExporter(SpanExporter):
    """Appends one JSON line per span to a file. The file is opened for every write, so a reset of the file is safe."""

    def __init__(self, path):
        self.path, self._lock = Path(path), threading.Lock()

    def export(self, spans) -> SpanExportResult:
        try:
            text = "".join(json.dumps(record(s), separators=(",", ":")) + "\n" for s in spans)
            with self._lock:
                self.path.parent.mkdir(parents=True, exist_ok=True)
                with self.path.open("a", encoding="utf-8") as f:
                    f.write(text)
        except OSError:
            return SpanExportResult.FAILURE
        return SpanExportResult.SUCCESS

    def shutdown(self) -> None:
        return None

    def force_flush(self, timeout_millis: int = 30000) -> bool:
        return True


class Stamp(SpanProcessor):
    """Writes the correlation id of the current request on every span as it starts."""

    def on_start(self, span, parent_context=None) -> None:
        cid = _CID.get()
        if cid:
            span.set_attribute("correlation_id", cid)

    def on_end(self, span) -> None:
        return None

    def shutdown(self) -> None:
        return None

    def force_flush(self, timeout_millis: int = 30000) -> bool:
        return True


def configure(path, service: str) -> bool:
    """Start writing spans to `path`, as `service`. A path of None (or empty) turns tracing off. Returns whether it is on."""
    global _provider
    with _lock:
        old, _provider = _provider, None
        if old is not None:
            old.shutdown()
        if path:
            provider = TracerProvider(resource=Resource.create({"service.name": service}), shutdown_on_exit=False)
            provider.add_span_processor(Stamp())
            provider.add_span_processor(SimpleSpanProcessor(JsonlExporter(path)))
            _provider = provider
        return _provider is not None


def enabled() -> bool:
    return _provider is not None


def bind(correlation_id: str):
    """Make `correlation_id` the id of the current request. Returns a token for unbind."""
    return _CID.set(correlation_id)


def unbind(token) -> None:
    _CID.reset(token)


def extract(headers):
    """The trace context a caller sent in `traceparent`. A missing or invalid header gives the current context (a new trace)."""
    return propagate.extract(dict(headers))


def inject_headers(headers: dict) -> dict:
    """Add `traceparent` for the current span to the headers of an outgoing call. Nothing is added when tracing is off."""
    propagate.inject(headers)
    return headers


@contextmanager
def span(name: str, boundary: str, kind: str = "internal", attributes: dict | None = None, context=None):
    """Run a block as one span. Yields the span, or None when tracing is off. An exception marks the span as an error."""
    provider = _provider
    if provider is None:
        yield None
        return
    tracer = provider.get_tracer("fde-lab")
    with tracer.start_as_current_span(name, context=context, kind=KINDS[kind], attributes={"fde.boundary": boundary, **(attributes or {})},
                                      record_exception=False, set_status_on_exception=False) as s:
        try:
            yield s
        except BaseException:
            s.set_status(Status(StatusCode.ERROR))
            raise


def db(operation: str):
    """A span for one unit of database work."""
    return span(f"db {operation}", "database", "client", {"db.system.name": "postgresql", "db.operation.name": operation})


def annotate(attributes: dict) -> None:
    """Add attributes to the span that is current now (does nothing when there is none)."""
    current = trace.get_current_span()
    if current.is_recording():
        for name, value in attributes.items():
            if value is not None:
                current.set_attribute(name, value)


def fail() -> None:
    """Mark the current span as an error."""
    current = trace.get_current_span()
    if current.is_recording():
        current.set_status(Status(StatusCode.ERROR))
