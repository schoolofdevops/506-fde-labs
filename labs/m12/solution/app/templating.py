"""Plain server-rendered pages. A template is an .html file in templates/ with $name placeholders."""
from __future__ import annotations

from html import escape
from pathlib import Path
from string import Template

TEMPLATES = Path(__file__).resolve().parent / "templates"


class Raw(str):
    """Text that is already HTML and must not be escaped again."""


def render(name: str, **values) -> str:
    safe = {k: v if isinstance(v, Raw) else escape(str(v)) for k, v in values.items()}
    return Template((TEMPLATES / f"{name}.html").read_text(encoding="utf-8")).substitute(safe)
