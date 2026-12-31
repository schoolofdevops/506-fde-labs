from pathlib import Path

from app.identity import Actor

APP_DIR = Path(__file__).resolve().parent.parent


def who(client, user=None, tenant=None):
    headers = {k: v for k, v in (("X-Lab-User", user), ("X-Lab-Tenant", tenant)) if v}
    return client.get("/tickets/TKT-48213", headers=headers)


def test_the_two_lab_headers_name_the_caller(client):
    page = who(client, "kenji", "corvane").text
    assert "kenji" in page and "admin" in page and "corvane" in page


def test_no_headers_means_the_default_analyst(client):
    assert "tomas" in who(client).text


def test_a_workload_identity_has_kind_workload():
    assert Actor("svc-sync", "corvane", "analyst", "workload").kind == "workload"


def test_an_unknown_user_is_refused(client):
    r = who(client, "mallory", "corvane")
    assert r.status_code == 403 and "permission_denied" in r.text


def test_the_lab_headers_are_read_in_one_place_only():
    readers = [p.name for p in APP_DIR.rglob("*.py") if "tests" not in p.parts and "X-Lab" in p.read_text()]
    assert readers == ["identity.py"]
