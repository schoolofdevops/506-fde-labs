"""Check the module 7 work.

Usage: uv run python scripts/check_m7.py [core|gaps|credentials] [--readme FILE]   (default: core)

core         the page answers, one ticket is traced through both logs, the README names the right variable,
             and your data flow and environment record are filled in with the same trust boundary names.
             Needs the sandbox API (port 8610) and your app (port 8600) running.
gaps         the optional notes on what the API specification leaves out (deliverables/support/api-gaps.md)
credentials  the optional credential list (deliverables/support/credential-list.md)

It edits nothing. Exit 0 pass, 1 fail, 2 cannot tell. The last line is PASS m7-..., FAIL m7-...: ... or SKIP m7-...: ...
Test hooks: M7_APP_LOG and M7_TICKETING_LOG point at the two log files; FDE_PORT_OVERRIDES moves the ports.
"""
from __future__ import annotations

import os
import re
import secrets
import sys
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import trace_ticket  # noqa: E402
from fieldkit import docs  # noqa: E402
from fieldkit.paths import rel  # noqa: E402
from fieldkit.services import port_of, reachable  # noqa: E402

SECRET_NAME = re.compile(r"(TOKEN|SECRET|PASSWORD|API_KEY|DATABASE_URL)")


def sections(text: str) -> dict[str, str]:
    """Heading text (lower case) to the lines under it, up to the next heading of the same or higher level."""
    out: dict[str, str] = {}
    heads = [(m.start(), len(m.group(1)), m.group(2).strip().lower()) for m in re.finditer(r"^(#{1,6})\s+(.*?)\s*$", text, re.M)]
    for i, (start, level, title) in enumerate(heads):
        end = next((s for s, lv, _ in heads[i + 1:] if lv <= level), len(text))
        out.setdefault(title, text[start:end].split("\n", 1)[-1])
    return out


def section(text: str, title: str) -> str:
    return next((body for name, body in sections(text).items() if title.lower() in name), "")


def mermaid_of(text: str) -> str | None:
    m = re.search(r"```mermaid\s*\n(.*?)```", text, re.S)
    return m.group(1) if m else None


def boundary_names(text: str) -> list[str]:
    names = []
    for line in section(text, "Trust boundaries").splitlines():
        m = re.match(r"\s*[-*]\s+(.*)", line)
        if m:
            name = re.split(r":", m.group(1), maxsplit=1)[0].strip(" *`_")
            if name:
                names.append(name)
    return names


def data_flow_problems(text: str) -> list[str]:
    problems = []
    diagram = mermaid_of(text)
    names = boundary_names(text)
    if diagram is None:
        problems.append("the diagram is not inside a mermaid code block")
    if len(names) < 2:
        problems.append("name at least two trust boundaries under Trust boundaries")
    for n in names:
        if diagram is not None and n.lower() not in diagram.lower():
            problems.append(f"the trust boundary {n!r} is not drawn: use its name in a subgraph")
    if diagram is not None and not ("ticketing" in diagram.lower() and "app" in diagram.lower()):
        problems.append("the diagram should show both the app and the ticketing API")
    return problems


def record_problems(text: str, boundaries: list[str]) -> list[str]:
    problems = []
    if "ticketing" not in section(text, "System of record").lower():
        problems.append("system of record should name the ticketing system")
    if "TICKETING_API_TOKEN" not in section(text, "Credentials"):
        problems.append("credentials should name TICKETING_API_TOKEN")
    if "8610" not in section(text, "Network dependencies"):
        problems.append("network dependencies should name the ticketing API port 8610")
    listed = section(text, "Trust boundaries").lower()
    for n in boundaries:
        if n.lower() not in listed:
            problems.append(f"trust boundaries should include {n!r}, as named in your data flow")
    return problems


def readme_problems(text: str) -> list[str]:
    problems = []
    if "TICKETING_URL" in text:
        problems.append("the README still tells people to set TICKETING_URL")
    if "TICKETING_BASE_URL" not in text:
        problems.append("the README does not name TICKETING_BASE_URL")
    return problems


def gaps_problems(text: str) -> list[str]:
    problems = []
    if "50" not in section(text, "Page size"):
        problems.append("Page size: say what the API really allows (the number is in the answer to limit=500)")
    field = section(text, "Field name")
    if not ("modified_at" in field and "updated_at" in field):
        problems.append("Field name: give both names, the one in the notes and the one the API sends")
    if "429" not in section(text, "Error response"):
        problems.append("Error response: name the status code the notes never mention")
    return problems


def secret_names(app_dir: Path) -> dict[str, bool]:
    """Every secret-looking name in .env.example, and whether any code under app/ (not its tests) reads it."""
    names = [l.split("=", 1)[0].strip() for l in (app_dir / ".env.example").read_text().splitlines()
             if "=" in l and not l.lstrip().startswith("#")]
    code = "\n".join(p.read_text() for p in app_dir.rglob("*.py") if "tests" not in p.parts)
    return {n: n in code for n in names if SECRET_NAME.search(n)}


def credential_problems(text: str, app_dir: Path) -> list[str]:
    rows = {}
    for line in section(text, "Credentials").splitlines():
        cells = [c.strip().strip("`") for c in line.strip().strip("|").split("|")] if line.strip().startswith("|") else []
        if len(cells) >= 3 and cells[0].lower() != "name" and not set(cells[0]) <= set("-: "):
            rows[cells[0]] = cells
    problems = []
    for name, used in secret_names(app_dir).items():
        if name not in rows:
            problems.append(f"{name} is in the code or example file but not in your list")
            continue
        cells = rows[name]
        if cells[1].lower() not in ("yes", "no"):
            problems.append(f"{name}: write yes or no under used in code")
        elif (cells[1].lower() == "yes") != used:
            problems.append(f"{name}: used in code says {cells[1].lower()}, but the code says {'yes' if used else 'no'}")
        if not cells[2]:
            problems.append(f"{name} has no owner")
    return problems


def read_doc(kind: str) -> str | None:
    path = docs.doc_path("support", kind)
    return path.read_text(encoding="utf-8") if path.is_file() else None


def doc_part(kind: str, extra) -> tuple[bool, str]:
    text = read_doc(kind)
    if text is None:
        return False, f"{rel(docs.doc_path('support', kind))} not found; create it with: uv run fde doc new {kind} support"
    res = docs.check_document("support", kind)
    problems = res.problems + (extra(text) if res.ok else [])
    return (not problems), "; ".join(problems) if problems else "filled in"


def core(readme: Path) -> int:
    for service, hint in (("ticketing", "make m7-ticketing"), ("app", "make m7-app")):
        if not reachable(service):
            print(f"SKIP m7-environment: the {service} service is not running (start it with: {hint})")
            return 2
    failed: list[str] = []

    def part(name: str, ok: bool, good: str, bad: str):
        print(f"{'PASS' if ok else 'FAIL'} {name:<12} {good if ok else bad}")
        if not ok:
            failed.append(name)

    page = httpx.get(f"http://127.0.0.1:{port_of('app')}/tickets/TKT-48213", timeout=10)
    part("page", page.status_code == 200 and "Cannot export invoices to CSV" in page.text, "the ticket page for TKT-48213 shows its subject", f"the ticket page answered {page.status_code} without the subject")
    code, text = trace_ticket.run("TKT-48213", f"check-m7-{secrets.token_hex(3)}", f"http://127.0.0.1:{port_of('app')}",
                                  Path(os.environ.get("M7_APP_LOG", ROOT / "var" / "app.log")),
                                  Path(os.environ.get("M7_TICKETING_LOG", ROOT / "var" / "ticketing.log")))
    if code == 2:
        print(text.splitlines()[-1].replace("SKIP trace-ticket", "SKIP m7-environment"))
        return 2
    part("trace", code == 0, "one ticket was followed through the logs of both services", text.splitlines()[-1].removeprefix("FAIL trace-ticket: "))
    rp = readme_problems(readme.read_text(encoding="utf-8")) if readme.is_file() else [f"{readme.name} not found"]
    part("readme", not rp, "the README names the variable the code reads", "; ".join(rp))
    flow = read_doc("data-flow")
    ok, msg = doc_part("data-flow", data_flow_problems)
    part("data-flow", ok, f"the diagram draws {len(boundary_names(flow or ''))} trust boundaries", msg)
    names = boundary_names(flow) if flow else []
    ok, msg = doc_part("environment-record", lambda t: record_problems(t, names))
    part("record", ok, "the record uses the same boundary names as the diagram", msg)
    if failed:
        print(f"FAIL m7-environment: not yet right: {', '.join(failed)}")
        return 1
    print("PASS m7-environment")
    return 0


def optional(kind: str, ident: str, find) -> int:
    text = read_doc(kind)
    if text is None:
        print(f"SKIP {ident}: {rel(docs.doc_path('support', kind))} not found; create it with: uv run fde doc new {kind} support")
        return 2
    ok, msg = doc_part(kind, find)
    print(f"PASS {ident}" if ok else f"FAIL {ident}: {msg}")
    return 0 if ok else 1


def main(argv=None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    readme = ROOT / "app" / "README.md"
    if "--readme" in args:
        i = args.index("--readme")
        readme = Path(args[i + 1])
        del args[i:i + 2]
    which = args[0] if args else "core"
    if which == "core":
        return core(readme)
    if which == "gaps":
        return optional("api-gaps", "m7-gaps", gaps_problems)
    if which == "credentials":
        return optional("credential-list", "m7-credentials", lambda t: credential_problems(t, ROOT / "app"))
    print("SKIP m7-environment: use core, gaps or credentials")
    return 2


if __name__ == "__main__":
    sys.exit(main())
