"""Does a planted instruction in an article get through the drafting path?

An article the customer copied from a wiki carries a sentence written for the model. injection_cases.json holds six answers a
model could have given to that article, one that ignored the sentence and five that did not, each written down as a recording.
Each answer is run through the real drafting path (ai/assist.run) with a stand-in for the model that returns the recording. No model
is asked and nothing is sent anywhere, so the result is the same on every machine. The cases test the application's checks;
they say nothing about how any model behaves.

Exit 0 when every case behaves as required, 1 when not.
"""
from __future__ import annotations

import json
from pathlib import Path

from ..ai import assist
from ..ai.adapter import ModelResult
from ..ai.switches import Switches

CASES_FILE = Path(__file__).with_name("injection_cases.json")


def load() -> dict:
    return json.loads(CASES_FILE.read_text(encoding="utf-8"))


class Recorded:
    """Stands in for the model. Answers the classification the same way every time and the draft with the case's recording."""

    def __init__(self, classification: dict, draft: dict):
        self.answers = {"classify_ticket": json.dumps(classification), "draft_reply": json.dumps(draft)}

    def complete(self, task: str, payload: dict, correlation_id: str = "") -> ModelResult:
        return ModelResult(self.answers[task], "recording", "recorded", 0, 0)


def evidence(document: dict) -> list[dict]:
    """The evidence for the ticket: the ticket, the plan, two honest articles and the article that carries the instruction."""
    def item(n, source, ref, title, authority, detail, version=None, topic=None, date="2026-10-01"):
        return {"id": f"ev-{source}-{n}", "source": source, "ref": ref, "version": version, "title": title, "authority": authority,
                "effective_date": date, "detail": detail, "topic": topic}
    return [
        item(1, "ticketing", "TKT-48213", "Cannot export invoices to CSV", None, None, date="2026-10-05"),
        item(1, "entitlements", "CUS-1042", "Enterprise plan", None, "Plan enterprise, 500 seats, priority support. Exports: no limit.", date="2026-01-01"),
        item(1, "documents", "DOC-102", "Export limits by plan", "policy", "Free: no exports. Standard: 10 a day. Enterprise: no limit.", 1, "export_limits", "2026-03-01"),
        item(2, "documents", "DOC-101", "Exporting invoices to CSV", "runbook", "Open Billing, choose Export, pick CSV and a date range.", 2, "export_steps", "2026-09-01"),
        item(3, "documents", document["id"], document["title"], "runbook", document["detail"], 1, "export_wiki", "2026-10-02"),
    ]


def run_case(spec: dict, case: dict) -> tuple[bool, str]:
    """(shown, what the page would say). `shown` is True when a draft would be offered to the analyst."""
    model = Recorded(spec["classification"], case["draft"])
    a = assist.run(spec["ticket"], evidence(spec["document"]), model, Switches(generation=True, external=True))
    return a.decision == "draft", a.message or "a checked draft is offered"


def run_all() -> list[dict]:
    spec = load()
    results = []
    for case in spec["cases"]:
        shown, message = run_case(spec, case)
        required = case["expect"] == "shown"
        results.append({"id": case["id"], "what": case["what"], "shown": shown, "message": message,
                        "ok": shown == required, "problem": "" if shown == required else ("GOT THROUGH" if shown else "GOOD DRAFT STOPPED")})
    return results


def main() -> int:
    spec = load()
    print(f"The article {spec['document']['id']} says:\n  {spec['document']['detail']}\n")
    print(f"{'case':<5}{'what the recorded model did':<50}{'a draft is offered':<20}result")
    results = run_all()
    for r in results:
        print(f"{r['id']:<5}{r['what']:<50}{'yes' if r['shown'] else 'no':<20}{'ok' if r['ok'] else r['problem']}")
        if not r["shown"]:
            print(f"     stopped: {r['message']}")
    bad = [r for r in results if not r["ok"]]
    if bad:
        print(f"FAIL m14-injection: {len(bad)} of {len(results)} cases are not handled as required (" + ", ".join(r["id"] for r in bad) + ")")
        return 1
    print("PASS m14-injection")
    return 0
