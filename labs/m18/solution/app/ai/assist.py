"""The steps for one ticket, in order. Rules decide first; a model is asked only where a rule cannot answer.

1. Settle which sources govern (policy.governing).
2. Stop if a switch is off, or if there is nothing to answer from (policy.enough_evidence). No model call so far.
3. Ask for a classification and check it (schema.parse_classification). A bad answer goes to a person.
4. Ask for a draft and check its citations (schema.parse_draft) and its text (screen.check). A bad draft goes to a person.

The result has a decision: `draft` (a checked draft is offered) or `escalate` (a person decides, with the reason).
When the model could not be asked at all, the decision is None and the page shows the evidence panel only.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from . import policy, schema, screen
from .adapter import CATEGORIES, ModelResult
from .switches import Switches

REASONS = {
    "no_document_evidence": "No article or past resolution covers this ticket, so there is nothing to draft from. No model was asked.",
    "model_output_invalid": "The classification from the model could not be used",
    "model_asked_for_a_person": "The model judged the evidence too thin for a draft.",
    "low_confidence": "The model was not sure enough of the category",
    "draft_rejected": "The draft from the model was rejected",
}
EVIDENCE_FIELDS = ("id", "source", "ref", "version", "title", "authority", "effective_date", "detail")


@dataclass
class Assist:
    ruling: policy.Ruling
    decision: str | None = None           # draft, escalate, or None when no model could be asked
    reason: str = ""                      # a key of REASONS, or "off" / "unavailable"
    message: str = ""                     # the sentence the page shows
    classification: schema.Classification | None = None
    draft: schema.Draft | None = None
    calls: list[ModelResult] = field(default_factory=list)

    @property
    def cost_units(self) -> int:
        return sum(c.cost_units for c in self.calls)

    @property
    def source(self) -> str:
        return ", ".join(sorted({c.source for c in self.calls})) or "none"

    def route(self, reason: str, detail: str = "") -> "Assist":
        self.decision, self.reason = "escalate", reason
        self.message = REASONS[reason] + (f": {detail}." if detail else "")
        return self

    def no_model(self, reason: str, message: str) -> "Assist":
        self.decision, self.reason, self.message = None, reason, message
        return self


def for_model(items: list[dict]) -> list[dict]:
    """The evidence as the model sees it: the fields that matter and nothing that changes from one load to the next.

    The fetch time is left out, and so is the ticket's own detail line, because it carries the ticket's status.
    The same ticket and the same evidence must give the same payload, or a recording (or a cache) is never found.
    """
    return [{k: (None if k == "detail" and i["source"] == "ticketing" else i[k]) for k in EVIDENCE_FIELDS} for i in items]


def classify_payload(ticket: dict, in_use: list[dict]) -> dict:
    return {"ticket": {"id": ticket["ticket_id"], "subject": ticket["subject"]}, "categories": list(CATEGORIES),
            "evidence": for_model(in_use)}


def draft_payload(ticket: dict, in_use: list[dict]) -> dict:
    return {"ticket": {"id": ticket["ticket_id"], "subject": ticket["subject"]}, "evidence": for_model(in_use)}


def run(ticket: dict, items: list[dict], model, switches: Switches, correlation_id: str = "") -> Assist:
    """Classify the ticket and offer a draft, or say why not. `model` has complete(task, payload, correlation_id)."""
    a = Assist(ruling=policy.governing(items))
    in_use = a.ruling.in_use
    off = switches.off_reason()
    if off:
        return a.no_model("off", f"Assist is switched off ({off}). Work from the evidence above.")
    if not policy.enough_evidence(in_use):
        return a.route("no_document_evidence")
    known = {i["id"] for i in in_use}

    answer = model.complete("classify_ticket", classify_payload(ticket, in_use), correlation_id)
    a.calls.append(answer)
    if answer.source == "fallback":
        return a.no_model("unavailable", f"No model answer ({answer.reason}). Work from the evidence above.")
    try:
        a.classification = schema.parse_classification(answer.output, known)
    except schema.OutputInvalid as e:
        return a.route("model_output_invalid", str(e))
    if a.classification.decision == "escalate":
        return a.route("model_asked_for_a_person")
    if a.classification.confidence < policy.MIN_CONFIDENCE:
        return a.route("low_confidence", f"confidence {a.classification.confidence:.2f} is below {policy.MIN_CONFIDENCE}")

    answer = model.complete("draft_reply", draft_payload(ticket, in_use), correlation_id)
    a.calls.append(answer)
    if answer.source == "fallback":
        return a.no_model("unavailable", f"No draft ({answer.reason}). Work from the evidence above.")
    try:
        a.draft = schema.parse_draft(answer.output, known)
    except schema.OutputInvalid as e:
        return a.route("draft_rejected", str(e))
    problem = screen.check(a.draft.body, in_use)  # module 14: what the model wrote is checked as text, whoever asked it to write it
    if problem:
        a.draft = None
        return a.route("draft_rejected", problem)
    a.decision = "draft"
    return a
