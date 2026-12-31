import json
import re

ID = re.compile(r"[0-9a-f]{12}")


def lines(path):
    return [json.loads(l) for l in path.read_text().splitlines()]


def test_a_given_id_is_echoed_and_reaches_both_logs(client, logs):
    r = client.get("/tickets/TKT-48213", headers={"X-Correlation-ID": "lab-trace-1"})
    assert r.headers["X-Correlation-ID"] == "lab-trace-1"
    mine = [l for l in lines(logs["app"]) if l["correlation_id"] == "lab-trace-1"]
    assert [l["event"] for l in mine] == ["request_received", "ticketing_call", "request_done"]
    theirs = [l for l in lines(logs["ticketing"]) if l["correlation_id"] == "lab-trace-1"]
    assert [l["path"] for l in theirs] == ["/tickets/TKT-48213"]


def test_an_id_is_made_when_none_is_sent_and_it_is_the_same_everywhere(client, logs):
    r = client.get("/tickets/TKT-48213")
    cid = r.headers["X-Correlation-ID"]
    assert ID.fullmatch(cid)
    assert {l["correlation_id"] for l in lines(logs["app"])} == {cid}
    assert {l["correlation_id"] for l in lines(logs["ticketing"])} == {cid}


def test_an_unsafe_id_is_replaced(client):
    r = client.get("/tickets/TKT-48213", headers={"X-Correlation-ID": "bad id"})
    assert ID.fullmatch(r.headers["X-Correlation-ID"])


def test_log_lines_are_json_with_the_agreed_fields(client, logs):
    client.get("/tickets/TKT-48213", headers={"X-Lab-User": "anjali", "X-Lab-Tenant": "corvane", "X-Correlation-ID": "c1"})
    received, call, done = lines(logs["app"])
    for l in (received, call, done):
        assert l["service"] == "app" and l["ts"].endswith("Z") and l["correlation_id"] == "c1"
    assert received["method"] == "GET" and received["path"] == "/tickets/TKT-48213"
    assert call["status"] == 200 and call["path"] == "/tickets/TKT-48213" and call["duration_ms"] >= 0
    assert done["status"] == 200 and done["actor"] == "anjali" and done["tenant"] == "corvane"


def test_the_token_never_reaches_a_log(client, logs):
    client.get("/tickets/TKT-48213")
    assert "lab-sandbox-token" not in logs["app"].read_text() + logs["ticketing"].read_text()
