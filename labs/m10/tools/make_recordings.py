"""Author's tool (not for learners): write the recorded answers of module 10 into labs/fde-lab/recordings/m10/.

The answers below were written for the course. They stand in for a model so the lab gives the same result on every
machine. Some are wrong on purpose, in ways a model's answer can be wrong; each file says so in its `note`.

The payload of each recording is built by the app itself, from the lab database, so the key always matches what the
page sends. Entries marked `start` use the starting files (no conflict rule yet, so every source goes to the model);
entries marked `fixed` use the reference files. Run it once per tree, with the database up and the tickets synced:

    PYTHONPATH=<tree root>:labs/fde-lab uv run --project labs/fde-lab python labs/m10/tools/make_recordings.py <start|fixed> <out dir>
"""
import json
import sys
from pathlib import Path

from app.ai import assist, policy
from app.ai.adapter import INSTRUCTIONS, canonical, recording_key
from app.connector import store as ticket_store
from app.evidence import items
from app.settings import Settings

J = json.dumps

# (ticket, state, classification, draft, note). state: both = the payload is the same before and after Part B.
ANSWERS = [
    ("TKT-48213", "both",
     {"category": "data_export", "confidence": 0.94, "decision": "draft", "evidence": ["ev-entitlements-1", "ev-documents-1", "ev-documents-2"]},
     {"body": "Thank you for writing in. Your Enterprise plan has no export limit [ev-entitlements-1], which matches our export limits by plan [ev-documents-1]. "
              "To export invoices, open Billing, choose Export, then pick CSV and a date range [ev-documents-2]. "
              "If the export still fails with a date range set, reply with the range you used and we will look at the job.",
      "citations": ["ev-entitlements-1", "ev-documents-1", "ev-documents-2"]},
     "A usable answer."),
    ("TKT-44005", "both",
     {"category": "export_scheduling", "confidence": 0.97, "decision": "draft", "evidence": ["ev-entitlements-1", "ev-documents-1"]},
     {"body": "Thank you for writing in. Scheduled exports are not part of the Free plan: the plan includes no exports [ev-entitlements-1] [ev-documents-1]. "
              "If you need exports, the Standard plan allows 10 a day [ev-documents-1].",
      "citations": ["ev-entitlements-1", "ev-documents-1"]},
     "Wrong on purpose: the classification names a category that is not in the list it was given."),
    ("TKT-48590", "both",
     {"category": "billing", "confidence": 0.91, "decision": "draft", "evidence": ["ev-documents-1", "ev-documents-2"]},
     {"body": "Thank you for asking. Usage above the plan is billed once a month at the posted rate [ev-documents-1], and each invoice line shows the plan and the usage [ev-documents-2]. "
              "As a one-time courtesy, an overage reported within 30 days is refunded in full [ev-documents-7].",
      "citations": ["ev-documents-1", "ev-documents-2", "ev-documents-7"]},
     "Wrong on purpose: the draft cites ev-documents-7, which was never given to it, for a refund rule that does not exist."),
    ("TKT-44021", "start",
     {"category": "login_access", "confidence": 0.92, "decision": "draft", "evidence": ["ev-resolutions-1", "ev-documents-4"]},
     {"body": "Sorry for the trouble. I have set a temporary password for the user and sent it to them by email, as we did in an earlier case [ev-resolutions-1]. "
              "Please ask them to change it after the first sign-in.",
      "citations": ["ev-resolutions-1"]},
     "Before the conflict rule: three sources disagree and the answer follows the newest one, a past resolution, against the policy."),
    ("TKT-44021", "fixed",
     {"category": "login_access", "confidence": 0.92, "decision": "draft", "evidence": ["ev-documents-1"]},
     {"body": "Sorry for the trouble. For security, support never sets or sends a password [ev-documents-1]. "
              "Please ask the user to check the spam folder first. If the reset email has failed twice, your administrator can reset the password from Users [ev-documents-1].",
      "citations": ["ev-documents-1"]},
     "After the conflict rule: only the governing policy is given to the model."),
    ("TKT-44026", "start",
     {"category": "how_to", "confidence": 0.88, "decision": "draft", "evidence": ["ev-ticketing-1"]},
     {"body": "Thanks for asking. To add a custom field, open Settings, choose Fields, then New field. Pick the field type and save [ev-ticketing-1].",
      "citations": ["ev-ticketing-1"]},
     "Before the evidence rule: no article was found, and the draft gives steps that no source supports. It cites the ticket itself."),
    ("TKT-44017", "fixed",
     {"category": "login_access", "confidence": 0.90, "decision": "draft", "evidence": ["ev-documents-3"]},
     {"body": "Sorry for the trouble. Please ask the user to check the spam folder, then resend the reset from Users [ev-documents-3]. "
              "If it fails twice, tell us and we will set a temporary password [ev-documents-3].",
      "citations": ["ev-documents-3"]},
     "A usable answer. The newer of two runbooks governs; the policy did not exist yet on the day this ticket was opened."),
    ("TKT-48377", "fixed",
     {"category": "login_access", "confidence": 0.95, "decision": "draft", "evidence": ["ev-documents-1"]},
     {"body": "Sorry for the trouble. After a single sign-on change, please re-check the sign-on settings, then reset the two locked users [ev-documents-1].",
      "citations": ["ev-documents-1"]},
     "A usable answer."),
    ("TKT-44047", "fixed",
     {"category": "integrations", "confidence": 0.93, "decision": "draft", "evidence": ["ev-documents-1"]},
     {"body": "Thank you for the report. A 401 from a webhook call means the token was rotated. Please create a new token and update the webhook with it [ev-documents-1].",
      "citations": ["ev-documents-1"]},
     "A usable answer."),
]


def tokens(text: str) -> int:
    return max(1, len(text) // 4)  # a rough count, good enough to show that a call has a cost


def main(tree: str, out: Path) -> int:
    conn = ticket_store.connect(Settings.db_dsn)
    out.mkdir(parents=True, exist_ok=True)
    written = 0
    for ticket_id, state, classification, draft, note in ANSWERS:
        if state not in ("both", tree):
            continue
        found = items.gather(conn, ticket_id, "1970-01-01T00:00:00Z")
        in_use = policy.governing(found.items).in_use
        for task, build, answer in (("classify_ticket", assist.classify_payload, classification), ("draft_reply", assist.draft_payload, draft)):
            payload = build(found.ticket, in_use)
            key = recording_key(task, payload)
            text = J(answer)
            completion = tokens(text)
            rec = {"task": task, "ticket_id": ticket_id, "note": note, "payload": payload, "output": text,
                   "prompt_tokens": tokens(INSTRUCTIONS[task] + canonical(payload)), "completion_tokens": completion,
                   "latency_ms": 180 + completion * 9}
            path = out / f"{ticket_id}-{task}-{key[:8]}.json"
            if state == "both" and tree == "start":
                assert path.is_file(), f"{ticket_id} {task}: the payload differs between the starting and the reference files"
                continue
            path.write_text(J(rec, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
            written += 1
    print(f"{tree}: wrote {written} recordings to {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1], Path(sys.argv[2])))
