"""How often each friction occurred, counted from what the application recorded in modules 13 to 21. Every row is `N of M` and says where it was counted."""
from __future__ import annotations

from ..metrics.report import table

REASON_WORDS = {
    "no_document_evidence": "no article or past resolution covers the ticket",
    "model_output_invalid": "the model's classification could not be used",
    "model_asked_for_a_person": "the model judged the evidence too thin",
    "low_confidence": "the model was not sure of the category",
    "draft_rejected": "the draft failed its checks",
    "unavailable": "no model answer was available",
    "off": "generation was switched off",
}
SERVED = "mode = 'served' AND correlation_id LIKE 'adopt-%'"


def collect(conn) -> dict | None:
    """The counts, or None when the observation is not loaded. `conn` has the search path of the schema app."""
    one = lambda sql: conn.execute(sql).fetchone()  # noqa: E731
    sessions = one("SELECT count(DISTINCT session), count(DISTINCT analyst), count(DISTINCT ticket_id), "
                   "count(DISTINCT session) FILTER (WHERE event = 'evidence_clicked'), "
                   "count(*) FILTER (WHERE event = 'assist_opened'), count(*) FILTER (WHERE event = 'draft_discarded') FROM session_events")
    if not sessions[0]:
        return None
    served = one(f"SELECT count(*), count(*) FILTER (WHERE decision IS DISTINCT FROM 'draft'), count(*) FILTER (WHERE source LIKE '%fallback%') "
                 f"FROM release_runs WHERE {SERVED}")
    reasons = conn.execute(f"SELECT reason, count(*) FROM release_runs WHERE {SERVED} AND decision IS DISTINCT FROM 'draft' "
                           "GROUP BY reason ORDER BY count(*) DESC, reason").fetchall()
    stored = one("SELECT count(*) FROM synced_tickets")[0]
    held = one("SELECT count(DISTINCT ticket_id) FROM sync_quarantine")[0]
    return {"sessions": sessions[0], "analysts": sessions[1], "tickets": sessions[2], "evidence_sessions": sessions[3],
            "assist_opened": sessions[4], "draft_discarded": sessions[5], "served": served[0], "no_draft": served[1], "fallback": served[2],
            "reasons": [(r or "(none)", n) for r, n in reasons], "stored": stored, "held": held}


def rows(f: dict, differ: tuple[int, int] | None) -> list[list[str]]:
    out = [["shown runs that gave no draft", str(f["no_draft"]), str(f["served"]), "app.release_runs, served runs"]]
    for reason, n in f["reasons"]:
        out.append([f"  {REASON_WORDS.get(reason, reason)}", str(n), str(f["no_draft"]), "app.release_runs, reason"])
    out += [
        ["shown runs answered from the fallback", str(f["fallback"]), str(f["served"]), "app.release_runs, source"],
        ["drafts opened, then discarded", str(f["draft_discarded"]), str(f["assist_opened"]), "app.session_events"],
        ["sessions where the evidence panel was opened", str(f["evidence_sessions"]), str(f["sessions"]), "app.session_events"],
        ["tickets the connector held back", str(f["held"]), str(f["stored"] + f["held"]), "app.sync_quarantine, app.synced_tickets"],
    ]
    if differ is not None:
        out.append(["connector settings that differ between two sources", str(differ[0]), str(differ[1]), "the two profile files"])
    return out


def render(f: dict, differ: tuple[int, int] | None) -> str:
    lines = ["Friction, counted from what the application recorded (one engagement, one observation)",
             table(["friction", "count", "out of", "counted in"], rows(f, differ)), ""]
    if differ is None:
        lines += ["The row for connector settings needs both profiles: run `uv run python -m app.reuse init` and fill in carrier.toml first.", ""]
    lines += [
        "What is thin or not known:",
        "  engagements: 1 of 1 is Corvane. Three engagements' worth is not available: this lab has one.",
        "    No other customer's data is here: write that nobody else is known to have this, not that others do.",
        f"  the observation: {f['sessions']} sessions, {f['analysts']} analysts, {f['tickets']} tickets.",
        "    It finds problems; it is not a rate for the whole team.",
        "  incident records: none are kept in this copy of the lab (module 17's incident is staged and put back).",
        "  connector faults: the sandbox faults are switched on by hand and none is recorded,",
        "    so the held count above describes the normal run only.",
    ]
    return "\n".join(lines) + "\n"
