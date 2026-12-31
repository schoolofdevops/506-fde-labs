from fastapi.testclient import TestClient

import web


def test_the_page_shows_a_table_with_every_region(monkeypatch):
    monkeypatch.setattr(web, "load_rows", lambda: [
        {"region": "north", "orders": 2, "revenue": 150.0},
        {"region": "south", "orders": 1, "revenue": 70.0},
    ])
    html = TestClient(web.app).get("/").text
    assert "<table" in html
    assert "north" in html and "150.00" in html
    assert "south" in html and "70.00" in html
