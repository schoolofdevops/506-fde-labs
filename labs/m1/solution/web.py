"""A small web view of the revenue report."""
from html import escape

from fastapi import FastAPI
from fastapi.responses import HTMLResponse

import report

app = FastAPI(title="Revenue by region")


def load_rows() -> list[dict]:
    return report.build_report()


def render_table(rows: list[dict]) -> str:
    body = "".join(
        f"<tr><td>{escape(r['region'])}</td><td>{r['orders']}</td><td>{r['revenue']:.2f}</td></tr>"
        for r in rows
    )
    return f"<table><tr><th>region</th><th>orders</th><th>revenue</th></tr>{body}</table>"


@app.get("/", response_class=HTMLResponse)
def index():
    return f"<h1>Revenue by region</h1>{render_table(load_rows())}"


@app.get("/report.json")
def report_json():
    return load_rows()
