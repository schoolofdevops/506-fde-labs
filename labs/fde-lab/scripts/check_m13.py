"""Check the module 13 work.

Usage: uv run python scripts/check_m13.py [core|questionnaire|comparison] [--root DIR]   (default: core)

core           tests      the module's tests pass (the egress rule, the guard in the model client, the review facts)
               guard      with EXTERNAL_MODEL_CALLS on a call goes through; with it off, none of the paths that ask a model
                          sends a request (counted at the model endpoint); a host that is not on the approved list is refused too
               fallback   with the switch off the fixed workflow still answers (three lookups, no model call)
               decision   deliverables/support/adr.md has its five sections and the Decision names the switch
questionnaire  (optional) deliverables/support/review-answers.md has the seven answers and names what is not built
comparison     (optional) deliverables/support/deployment-comparison.md compares the three models and picks one

The core needs the lab database (5460), the sandbox ticketing API (8610) and the model endpoint with recorded answers (8613).
It re-creates the module's tables, syncs the 60 tickets and puts both switches back to on when it ends. It does not start the
page and never writes your documents. Exit 0 pass, 1 fail, 2 cannot tell. The last line is PASS m13-..., FAIL m13-...: ... or SKIP m13-...: ...
--root DIR checks the app in DIR/app and the documents in DIR/deliverables instead of this folder.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from fieldkit import docs, services  # noqa: E402

TOKEN = "lab-sandbox-token-not-real"
FINAL = {"core": "m13-architecture", "questionnaire": "m13-questionnaire", "comparison": "m13-comparison"}
TESTS = ("app/tests/test_egress.py", "app/tests/test_model_guard.py", "app/tests/test_review.py")
TICKET = "TKT-48213"
NOT_BUILT = re.compile(r"not built|not yet built|none exists|does not exist|no such", re.I)


class Env:
    def __init__(self, root: Path):
        self.root = root
        self.tmp = Path(tempfile.mkdtemp(prefix="m13check-"))
        base = {k: os.environ[k] for k in ("HOME", "PATH", "TERM", "LANG") if k in os.environ}
        self.env = {**base, "PYTHONPATH": f"{root}{os.pathsep}{ROOT}", "PYTHONDONTWRITEBYTECODE": "1", "TICKETING_API_TOKEN": TOKEN,
                    "TICKETING_BASE_URL": f"http://127.0.0.1:{services.port_of('ticketing')}",
                    "APP_LOG_FILE": str(self.tmp / "app.log"),
                    "APP_DB_DSN": f"postgresql://lab:lab@127.0.0.1:{services.port_of('postgres')}/fde",
                    "MODEL_BASE_URL": f"http://127.0.0.1:{services.port_of('model')}/v1", "MODEL_API_KEY": "lab-model-key-not-real",
                    "MODEL_NAME": "recorded", "GENERATION_ENABLED": "on", "EXTERNAL_MODEL_CALLS": "on"}

    def run(self, *args: str, timeout: int = 120, **extra) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, *args], cwd=self.root, env={**self.env, **extra}, capture_output=True, text=True, timeout=timeout)

    def prepare(self) -> bool:
        services.send_fault("ticketing", "off")
        services.send_fault("model", "off")
        steps = [("-m", "app.connector", "migrate"), ("-m", "app.evidence", "migrate"), ("-m", "app.ai", "migrate"),
                 ("-m", "app.actions", "migrate"), ("-m", "app.connector", "sync", "--full")]
        return all(any(self.run(*s).returncode == 0 for _ in range(3)) for s in steps)

    def calls(self) -> int | None:
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{services.port_of('model')}/_lab/calls", timeout=3) as r:
                return int(json.load(r)["completions"])
        except (OSError, ValueError, KeyError):
            return None

    def switch(self, value: str) -> None:
        self.run("-m", "app.ai", "switch", "EXTERNAL_MODEL_CALLS", value)

    def doc(self, kind: str) -> str | None:
        p = self.root / "deliverables" / "support" / f"{kind}.md"
        return p.read_text(encoding="utf-8") if p.is_file() else None


def section(text: str, title: str) -> str:
    m = re.search(rf"^##\s+{re.escape(title)}\s*\n(.*?)(?=^##\s|\Z)", text, re.M | re.S)
    body = re.sub(r"<!--.*?-->", "", m.group(1), flags=re.S) if m else ""
    return body.strip()


# --- core -------------------------------------------------------------------------------------------------

def part_tests(e: Env) -> str | None:
    p = e.run("-m", "pytest", *TESTS, "-q", "-p", "no:cacheprovider", timeout=400)
    tail = (p.stdout.strip().splitlines() or ["no output"])[-1]
    return None if p.returncode == 0 else f"the tests fail ({tail})"


def part_guard(e: Env) -> str | None:
    e.switch("on")
    before = e.calls()
    if before is None:
        return "the model endpoint did not answer on /_lab/calls"
    ask = e.run("-m", "app.ai", "ask", "classify_ticket", TICKET)
    if ask.returncode != 0 or e.calls() != before + 1:
        return "with the switch on, a call to the model should go through (uv run python -m app.ai ask classify_ticket " + TICKET + ")"
    e.switch("off")
    try:
        mark = e.calls()
        for label, args in (("ai ask", ("-m", "app.ai", "ask", "classify_ticket", TICKET)),
                            ("actions compare", ("-m", "app.actions", "compare", TICKET))):
            e.run(*args)
            now = e.calls()
            if now != mark:
                return f"with EXTERNAL_MODEL_CALLS off, `{label}` still sent {now - mark} request(s) to the model endpoint"
    finally:
        e.switch("on")
    other = e.run("-m", "app.ai", "ask", "classify_ticket", TICKET, MODEL_ALLOWED_HOSTS="models.example")
    if other.returncode == 0 or e.calls() != mark:
        return "a host that is not on MODEL_ALLOWED_HOSTS should be refused before any request is sent"
    return None


def part_fallback(e: Env) -> str | None:
    e.switch("off")
    try:
        p = e.run("-m", "app.actions", "compare", TICKET, "--json")
    finally:
        e.switch("on")
    try:
        data = json.loads(p.stdout)
    except ValueError:
        return "`uv run python -m app.actions compare " + TICKET + "` did not answer while the switch was off"
    if p.returncode != 0 or data.get("fixed", {}).get("lookups") != 3 or data.get("fixed", {}).get("model_calls") != 0:
        return "with the switch off the fixed workflow should still make its three lookups and no model call"
    if "EXTERNAL_MODEL_CALLS" not in str(data.get("blocked", "")):
        return "the answer should say the model was not asked because EXTERNAL_MODEL_CALLS is off"
    return None


def part_decision(e: Env) -> str | None:
    text = e.doc("adr")
    if text is None:
        return "deliverables/support/adr.md is not there (uv run fde doc new adr support)"
    res = docs.check_text(docs.load_spec("support", "adr"), text)
    if not res.ok:
        return "the decision record is not complete: " + "; ".join(res.problems[:3])
    if "EXTERNAL_MODEL_CALLS" not in section(text, "Decision"):
        return "the Decision should name the setting that puts it in force (EXTERNAL_MODEL_CALLS)"
    return None


# --- optional ---------------------------------------------------------------------------------------------

def part_questionnaire(e: Env) -> str | None:
    text = e.doc("review-answers")
    if text is None:
        return "deliverables/support/review-answers.md is not there (uv run fde doc new review-answers support)"
    res = docs.check_text(docs.load_spec("support", "review-answers"), text)
    if not res.ok:
        return "the answers are not complete: " + "; ".join(res.problems[:3])
    if len(NOT_BUILT.findall(text)) < 3:
        return "an honest set of answers says where nothing is built yet: at least three of the seven should say so"
    return None


def part_comparison(e: Env) -> str | None:
    text = e.doc("deployment-comparison")
    if text is None:
        return "deliverables/support/deployment-comparison.md is not there (uv run fde doc new deployment-comparison support)"
    res = docs.check_text(docs.load_spec("support", "deployment-comparison"), text)
    if not res.ok:
        return "the comparison is not complete: " + "; ".join(res.problems[:3])
    if section(text, "Best fit for this customer").strip().lower() != "restricted-network":
        return "this customer's board has ruled out outside model calls: the best fit is restricted-network"
    return None


GROUPS = {
    "core": [("tests", part_tests), ("guard", part_guard), ("fallback", part_fallback), ("decision", part_decision)],
    "questionnaire": [("questionnaire", part_questionnaire)],
    "comparison": [("comparison", part_comparison)],
}
NEEDS = {"core": ("postgres", "ticketing", "model"), "questionnaire": (), "comparison": ()}
START_HINT = {"ticketing": "make m13-mocks", "model": "make m13-mocks", "postgres": "make db-up"}


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(add_help=False)
    ap.add_argument("which", nargs="?", default="core")
    ap.add_argument("--root", default=str(ROOT))
    try:
        a = ap.parse_args(argv)
    except SystemExit:
        print("SKIP m13-architecture: usage: check_m13.py [core|questionnaire|comparison] [--root DIR]")
        return 2
    which, root = a.which, Path(a.root).resolve()
    if which not in GROUPS:
        print("SKIP m13-architecture: use core, questionnaire or comparison")
        return 2
    final = FINAL[which]
    down = [s for s in NEEDS[which] if not services.reachable(s)]
    if down:
        print(f"SKIP {final}: not running: " + ", ".join(f"{s} (start it with: {START_HINT[s]})" for s in down))
        return 2
    if not (root / "app" / "review").is_dir():
        print(f"SKIP {final}: there is no app/review in {root}")
        return 2
    e = Env(root)
    failed = []
    try:
        if NEEDS[which] and not e.prepare():
            print(f"SKIP {final}: the tables could not be created or the tickets could not be synced")
            return 2
        for name, fn in GROUPS[which]:
            problem = fn(e)
            if problem:
                failed.append(name)
                print(f"FAIL {name}: {problem}")
            else:
                print(f"PASS {name}")
    finally:
        if NEEDS[which]:
            e.switch("on")
            services.send_fault("ticketing", "off")
            services.send_fault("model", "off")
    if failed:
        print(f"FAIL {final}: not yet right: {', '.join(failed)}")
        return 1
    print(f"PASS {final}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
