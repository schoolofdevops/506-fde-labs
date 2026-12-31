import httpx
from fastapi.testclient import TestClient

from app.main import create_app
from app.settings import Settings
from app.templating import Raw, render


def test_health(client):
    assert client.get("/health").json() == {"status": "ok", "service": "app"}


def test_ticket_page_shows_the_ticket_and_every_event(client):
    r = client.get("/tickets/TKT-48377")
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/html")
    for text in ("TKT-48377", "CUS-2210", "Two users locked out after single sign-on change", "login_access", "closed", "reopen"):
        assert text in r.text
    assert r.text.count("<tr>") == 1 + 6  # a header row and six events


def test_unknown_ticket_is_a_404_page_with_the_error_code(client):
    r = client.get("/tickets/TKT-99999")
    assert r.status_code == 404 and "not_found" in r.text


def test_a_malformed_id_is_not_sent_to_the_ticketing_api(client, logs):
    assert client.get("/tickets/not-a-ticket").status_code == 404
    assert not logs["ticketing"].exists() or "not-a-ticket" not in logs["ticketing"].read_text()


def test_ticketing_down_is_a_502_page(logs, tmp_path):
    s = Settings(ticketing_base_url="http://127.0.0.1:1", ticketing_api_token="t", log_file=logs["app"], request_timeout=1.0)
    with TestClient(create_app(s)) as c:
        r = c.get("/tickets/TKT-48213")
    assert r.status_code == 502 and "source_unavailable" in r.text


def test_a_wrong_token_is_a_502_page(settings):
    bad = Settings(**{**settings.__dict__, "ticketing_api_token": "wrong"})
    with TestClient(create_app(bad)) as c:
        r = c.get("/tickets/TKT-48213")
    assert r.status_code == 502 and "source_unavailable" in r.text


def test_the_index_links_to_tickets(client):
    r = client.get("/")
    assert r.status_code == 200 and "/tickets/TKT-44000" in r.text and r.text.count("<li>") == 20


def test_render_escapes_values_unless_they_are_marked_raw():
    out = render("error", status="404", code="<b>x</b>", message=Raw("<i>ok</i>"))
    assert "&lt;b&gt;x&lt;/b&gt;" in out and "<i>ok</i>" in out
