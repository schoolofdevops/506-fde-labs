"""A small web view of the revenue report."""
from fastapi import FastAPI
from fastapi.responses import HTMLResponse

import report

app = FastAPI(title="Revenue by region")


def load_rows() -> list[dict]:
    return report.build_report()


@app.get("/", response_class=HTMLResponse)
def index():
    rows = load_rows()
    return "<h1>Revenue by region</h1><p>Nothing to show yet.</p>"


@app.get("/report.json")
def report_json():
    return load_rows()
