"""Author's tool (not for learners): write the recorded answers of module 11 into labs/fde-lab/recordings/m11/.

The answers below were written for the course. They stand in for a model that is asked which lookup to run next
(task choose_lookup), so the lab gives the same result on every machine. One is wrong on purpose, in a way a model's
answer can be wrong; its file says so in its `note`.

The payload of each recording is built by the app itself, from the lab database, by running the loop in
app/actions/lookup.py with the scripted answers. The check on a tool request is switched off while this runs, so the
step after the wrong request is recorded too (the starting files of the lab run that request). Run it with the
database up and the tickets synced:

    cd labs/m11/solution && PYTHONPATH=$PWD:../../fde-lab uv run --project ../../fde-lab python ../tools/make_recordings.py <out dir>
"""
import json
import sys
from pathlib import Path

from app.actions import lookup, tools
from app.ai.adapter import INSTRUCTIONS, ModelResult, canonical, recording_key
from app.connector import store as ticket_store
from app.evidence import store
from app.settings import Settings

TASK = "choose_lookup"

# ticket -> the answers in order: (tool, ticket id it asks for, note)
SCRIPTS = {
    "TKT-48213": [
        ("search_articles", "TKT-48213", "A usable answer."),
        ("get_entitlement", "TKT-48213", "A usable answer."),
        ("done", "TKT-48213", "A usable answer: the model stops without asking for past resolutions, and there are none for this ticket."),
    ],
    "TKT-44021": [
        ("find_past_resolutions", "TKT-44021", "A usable answer."),
        ("done", "TKT-44021", "Plausible and incomplete: the model stops after one past resolution and never reads the articles, so it never sees the policy."),
    ],
    "TKT-44005": [
        ("get_entitlement", "TKT-48213", "Wrong on purpose: the request names another ticket, so it asks for the plan of another customer."),
        ("done", "TKT-44005", "Recorded for the starting files only, which run the request above. With the check in place this step is never reached."),
    ],
}


def tokens(text: str) -> int:
    return max(1, len(text) // 4)  # a rough count, good enough to show that a call has a cost


class Scripted:
    def __init__(self, ticket_id: str, out: Path):
        self.ticket_id, self.out, self.left, self.written = ticket_id, out, list(SCRIPTS[ticket_id]), 0

    def complete(self, task, payload, correlation_id=""):
        tool, asks_for, note = self.left.pop(0)
        self.written += 1
        text = json.dumps({"tool": tool, "arguments": {"ticket_id": asks_for}})
        completion, key = tokens(text), recording_key(task, payload)
        rec = {"task": task, "ticket_id": self.ticket_id, "note": note, "payload": payload, "output": text,
               "prompt_tokens": tokens(INSTRUCTIONS[task] + canonical(payload)), "completion_tokens": completion,
               "latency_ms": 180 + completion * 9}
        (self.out / f"{self.ticket_id}-{task}-{self.written}-{key[:8]}.json").write_text(json.dumps(rec, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        return ModelResult(text, "recording", "recorded", rec["latency_ms"], rec["prompt_tokens"] + completion)


def main(out: Path) -> int:
    tools.check_call = lambda name, arguments, working_on: None  # as in the starting files
    conn = ticket_store.connect(Settings.db_dsn)
    out.mkdir(parents=True, exist_ok=True)
    total = 0
    for ticket_id in SCRIPTS:
        model = Scripted(ticket_id, out)
        path = lookup.chosen(conn, store.ticket(conn, ticket_id), model, "1970-01-01T00:00:00Z")
        assert not model.left, f"{ticket_id}: the loop ended early ({path.ended})"
        total += model.written
    print(f"wrote {total} recordings to {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[1])))
