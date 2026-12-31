"""Reading spans back (module 16): the tree, the traces list and the measures. Pure: the spans are made here, nothing is running."""
from app.observe import report, rules


def sp(name, boundary, start_us, ms, parent=None, span_id=None, trace="t1", cid="c1", status="ok", **attrs):
    return {"trace_id": trace, "span_id": span_id or name, "parent_id": parent, "name": name, "service": "x", "boundary": boundary,
            "correlation_id": cid, "start": "2026-01-01T00:00:00.000Z", "start_us": start_us, "duration_ms": ms, "status": status, "attrs": attrs}


def request(i, status=200, ms=100, **attrs):
    return sp(f"GET /tickets/{{ticket_id}}#{i}", "api", i * 1000, ms, span_id=f"r{i}", **{"http.response.status_code": status, **attrs})


def test_load_skips_a_missing_file_and_a_half_written_line(tmp_path):
    assert report.load(tmp_path / "none.jsonl") == []
    f = tmp_path / "t.jsonl"
    f.write_text('{"a": 1}\n{"b"\n{"c": 2}\n')
    assert report.load(f) == [{"a": 1}, {"c": 2}]


def test_the_tree_puts_a_parent_before_its_children_by_start_time():
    spans = [sp("db", "database", 30, 5, parent="api"), sp("browser", "browser", 0, 90), sp("api", "api", 10, 80, parent="browser"),
             sp("model", "model", 50, 20, parent="api")]
    assert [(d, s["name"]) for d, s in report.tree(spans)] == [(0, "browser"), (1, "api"), (2, "db"), (2, "model")]


def test_a_span_whose_parent_is_not_in_the_list_is_a_root():
    assert report.tree([sp("api", "api", 0, 5, parent="somewhere-else")])[0][0] == 0


def test_a_trace_prints_a_header_row_the_boundaries_and_one_line_per_span():
    spans = [sp("browser", "browser", 0, 90), sp("api", "api", 10, 80, parent="browser"), sp("db", "database", 30, 5, parent="api")]
    text = report.render_trace("c1", spans)
    assert text.splitlines()[0] == "correlation id c1: 1 trace, 3 spans, boundaries: browser, api, database"
    assert "boundary" in text and "took ms" in text and text.count("\n") >= 6


def test_two_traces_under_one_correlation_id_are_both_shown():
    spans = [sp("browser", "browser", 0, 90, trace="a"), sp("api", "api", 10, 80, trace="b")]
    assert report.render_trace("c1", spans).splitlines()[0].startswith("correlation id c1: 2 traces, 2 spans")


def test_the_traces_list_has_a_header_row_and_the_newest_id_first():
    spans = [sp("a", "api", 0, 5, cid="old"), sp("b", "api", 9000, 5, cid="new")]
    rows = report.render_traces(spans).splitlines()
    assert rows[0].startswith("correlation id") and rows[1].startswith("new") and rows[2].startswith("old")


def test_requests_availability_and_the_percentiles_come_from_the_page_spans():
    spans = [request(i, ms=100 + i) for i in range(9)] + [request(9, status=500, ms=500)]
    m = report.measures(spans, stale=0, synced=60)
    assert (m["requests"], m["errors"], m["availability_pct"]) == (10, 1, 90.0)
    assert m["p50_ms"] == 104 and m["p95_ms"] == 500


def test_a_request_to_a_client_error_is_not_a_failure_of_the_page():
    assert report.measures([request(0, status=403), request(1, status=404)], 0, 0)["errors"] == 0


def test_model_spend_and_calls_with_no_answer_are_counted_from_the_model_spans():
    spans = [sp("model classify_ticket", "model", 1, 5, **{"fde.model.cost_units": 400, "fde.model.fallback": False}),
             sp("model draft_reply", "model", 2, 5, **{"fde.model.cost_units": 439, "fde.model.fallback": False}),
             sp("model classify_ticket", "model", 3, 5, **{"fde.model.cost_units": 0, "fde.model.fallback": True})]
    m = report.measures(spans, 0, 0)
    assert (m["model_calls"], m["model_no_answer"], m["spend_units"]) == (3, 1, 839)


def test_an_assist_run_without_a_draft_is_an_abstention():
    spans = [sp("assist", "api", 1, 5, **{"fde.ai.decision": "draft"}), sp("assist", "api", 2, 5, **{"fde.ai.decision": "escalate"}),
             sp("assist", "api", 3, 5, **{"fde.ai.decision": "none"})]
    m = report.measures(spans, 0, 0)
    assert (m["assists"], m["drafts_offered"], m["abstentions"]) == (3, 1, 2)


def test_only_a_successful_outcome_request_counts_as_accepted_edited_or_rejected():
    spans = [request(0, status=303, **{"fde.draft.outcome": "accepted"}), request(1, status=303, **{"fde.draft.outcome": "rejected"}),
             request(2, status=403, **{"fde.draft.outcome": "accepted"})]
    m = report.measures(spans, 0, 0)
    assert (m["accepted"], m["edited"], m["rejected"]) == (1, 0, 1)


def test_without_a_stale_count_the_alert_input_skips_the_stale_check():
    m = report.measures([request(0)], stale=None, synced=None)
    assert report.alert_input(m)["synced"] == 0 and report.alert_input(m)["stale"] == 0


def test_the_boundary_table_has_one_row_per_boundary_and_the_slowest_is_visible():
    rows = {r["boundary"]: r for r in report.boundary_rows([sp("m", "model", 1, 3000), sp("d", "database", 2, 4)])}
    assert list(rows) == ["browser", "api", "connector", "database", "model"]
    assert rows["model"]["p95_ms"] == 3000 and rows["database"]["spans"] == 1 and rows["connector"]["spans"] == 0


def test_the_category_table_counts_assists_offers_abstentions_and_outcomes_per_category():
    spans = [sp("assist", "api", 1, 5, **{"fde.ai.decision": "draft", "fde.category": "billing"}),
             sp("assist", "api", 2, 5, **{"fde.ai.decision": "escalate", "fde.category": "billing"}),
             request(3, status=303, **{"fde.draft.outcome": "accepted", "fde.category": "billing"})]
    assert report.category_rows(spans) == [{"category": "billing", "assisted": 2, "offered": 1, "abstained": 1, "accepted": 1, "edited": 0, "rejected": 0}]


def test_the_report_prints_a_header_row_and_says_how_each_number_is_counted():
    m = report.measures([request(0)], stale=0, synced=60)
    text = report.render_report(m, report.boundary_rows([]))
    assert "measure" in text and "how it is counted" in text and "model spend" in text and "0 of 60" in text
    assert f"older than {rules.STALE_AFTER_MINUTES} minutes" in text


def test_the_report_says_unknown_when_the_database_could_not_be_read():
    assert "unknown" in report.render_report(report.measures([], None, None), report.boundary_rows([]))


def test_the_p95_line_reads_as_plain_english_and_keeps_nearest_rank():
    text = report.render_report(report.measures([request(0)], stale=0, synced=60), report.boundary_rows([]))
    assert "95 of every 100 requests were at least this fast (nearest rank)" in text
    assert "were faster" not in text
