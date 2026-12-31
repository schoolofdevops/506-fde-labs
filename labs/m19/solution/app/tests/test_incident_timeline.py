"""The timeline rebuilt from spans (module 17). Pure: spans are plain dicts, nothing is running."""
from app.incident import timeline


def sync(at, cid, status, records=None):
    return {"name": "connector sync", "boundary": "connector", "correlation_id": cid, "start_us": at, "status": status,
            "attrs": {"fde.sync.records": records} if records is not None else {}}


def read(at, cid, code):
    return {"name": "GET /tickets", "boundary": "connector", "correlation_id": cid, "start_us": at, "status": "error" if code == 429 else "ok",
            "attrs": {"http.response.status_code": code}}


def page(at, ticket, age, decision="draft", blocked=False):
    attrs = {"fde.ticket_id": ticket, "fde.copy_age_minutes": age, "fde.ai.decision": decision}
    if blocked:
        attrs["fde.draft.blocked"] = True
    return {"name": "assist", "boundary": "api", "correlation_id": "c-" + ticket, "start_us": at, "status": "unset", "attrs": attrs}


def test_a_failed_sync_says_how_many_list_reads_answered_429():
    spans = [sync(10, "run-a", "error"), read(11, "run-a", 429), read(12, "run-a", 429), read(13, "other", 200)]
    rows = timeline.build(spans, 60)
    assert [r["result"] for r in rows] == ["failed: 2 of 2 list reads answered 429"]


def test_a_sync_that_worked_says_how_many_tickets_it_read():
    assert timeline.build([sync(10, "run-b", "unset", 60), read(11, "run-b", 200)], 60)[0]["result"] == "ok: 60 tickets read"


def test_consecutive_pages_of_one_kind_are_one_row_with_the_oldest_copy():
    rows = timeline.build([page(1, "T1", 180), page(2, "T2", 181), page(3, "T3", 5)], 60)
    assert [r["what"] for r in rows] == ["2 pages offered a draft", "1 page answered"]
    assert "oldest 181" in rows[0]["result"]


def test_a_refused_draft_is_its_own_kind_of_row():
    rows = timeline.build([page(1, "T1", 180, decision="none", blocked=True)], 60)
    assert rows[0]["what"] == "1 page refused a draft"


def test_rows_come_in_the_order_they_started_and_the_table_has_a_header():
    rows = timeline.build([page(5, "T1", 180), sync(1, "run-a", "error"), read(2, "run-a", 429)], 60)
    assert [r["boundary"] for r in rows] == ["connector", "api"]
    text = timeline.render(rows, 60)
    assert text.splitlines()[2].split() == ["elapsed", "boundary", "what", "result"]


def test_no_spans_give_a_sentence_not_an_empty_table():
    assert "no sync run" in timeline.render([], 60)


def test_a_count_of_exactly_one_is_singular():
    assert [timeline.count(n, "minute") for n in (0, 1, 2, 60)] == ["0 minutes", "1 minute", "2 minutes", "60 minutes"]
    assert timeline.build([sync(10, "run-c", "unset", 1)], 60)[0]["result"] == "ok: 1 ticket read"
    assert timeline.build([page(10, "TKT-1", 5)], 1)[0]["result"] == "copy older than 1 minute (oldest 5)"
