"""Check the module 22 work.

Usage: uv run python scripts/check_m22.py [core|proposal|wording] [--root DIR]   (default: core)

core      tests      the module's tests pass (map a record through a profile, the profiles and the inventory, the contract for each source)
          load       the observation loads on the real page and the practice weeks load (21 sessions, 560 cases)
          profiles   deliverables/support/profiles/corvane.toml and carrier.toml each print a table and pass; the Corvane file says what the
                     connector's own code says; the starter for the second source fails with exactly 16 blank settings
          contract   the six contract tests pass for both profiles (12 cases)
          run        both sources are read live with the shared reader: the counts equal an independent count of the seeded sources, the
                     numbers add up, the carrier's first time is written in UTC
          inventory  the three tables print with their header rows, no traceback and no raw value, and the counts agree with the profiles
          evidence   the friction table prints with its header row; the no-draft count equals the funnel's, the reasons add up to it, the
                     session counts equal a count of the recorded file, the connector count equals the seeded sources, the thin lines are printed
proposal  (optional) deliverables/support/product-proposal.md passes `fde doc check product-proposal support`, has a count written as N of M, a
                     date and a statement of what is not known, and a copy with blame wording fails; the checkpoint lists the memo as present

wording   (optional) needs no service: copies of the reference proposal with blame wording (the product team, the customer) and with a promised
                     saving are each refused with the check's own message; the reference copy passes; only a temp folder is written

The core check needs the lab database (5460), the sandbox ticketing API (8610), the carrier API (8611) and the model endpoint (8613). It starts
its own copy of the page on port 8600 (so 8600 must be free), EMPTIES the approvals, the audit records, the notes, the usage events, the release
runs, the stored sessions and the practice cases, and reloads the plans and articles (never the customer's data). Your own files under
deliverables/ are read, never changed. Exit 0 pass, 1 fail, 2 cannot tell. The last line is PASS m22-..., FAIL m22-...: ... or SKIP m22-...: ...
--root DIR checks the app in DIR/app (and the files in DIR/deliverables) instead of this folder.
"""
from __future__ import annotations

import argparse
import json
import math
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

import check_m19 as base  # noqa: E402  (the environment, the page and the tables are the same as module 19's)
from fieldkit import docs, services  # noqa: E402

FINAL = {"core": "m22-reuse", "proposal": "m22-proposal", "wording": "m22-wording"}
BLAME_REFUSAL = "contains wording that blames a person or a team (not allowed here)"
PROMISE_REFUSAL = "promises a saving or claims demand the lab has no data for (not allowed here)"
WORDING_CASES = (
    ("blames the product team", "\n\nThe product team was careless.\n", BLAME_REFUSAL),
    ("blames the customer", "\n\nIt is their fault, the customer should have known.\n", BLAME_REFUSAL),
    ("promises a saving", "\n\nCustomers want this, and it will save INR 10,000 a month.\n", PROMISE_REFUSAL),
)
TESTS = ("app/tests/test_reuse_mapping.py", "app/tests/test_reuse_profile.py", "app/tests/test_connector_contract.py")
CONTRACT = "app/tests/test_connector_contract.py"
PROFILES = Path("deliverables") / "support" / "profiles"
SUPPORT = Path("deliverables") / "support"
BLAME = "\n\nThe product team was careless.\n"
PAGE = 25


def no_trailing_space(text: str) -> bool:
    return text.endswith("\n") and all(l == l.rstrip() for l in text.splitlines())


def clean(text: str, err: str = "") -> bool:
    return "Traceback" not in text + err and not re.search(r"\{\s*['\"]|<class ", text) and no_trailing_space(text)


def probe(e: base.Env, code: str):
    p = e.run("-c", "import json\n" + code)
    try:
        return json.loads(p.stdout) if p.returncode == 0 else None
    except ValueError:
        return None


def reuse(e: base.Env, *args: str, cwd: Path | None = None, timeout: int = 180) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, "-m", "app.reuse", *args], cwd=cwd or e.root, env=e.env, capture_output=True, text=True, timeout=timeout)


def seeds(e: base.Env) -> dict | None:
    """The two seeded sources counted without the app's mapping: records, distinct ids, and the connector's own count of the ones it holds back."""
    return probe(e, "from mocks.carrier.seed import events\nfrom mocks.ticketing.seed import tickets\nfrom app.connector import rules\n"
                    "ev = events()\ntk = [{k: v for k, v in t.items() if k != 'events'} for t in tickets()]\n"
                    "good, bad = rules.validate(tk)\n"
                    "print(json.dumps({'carrier': {'n': len(ev), 'distinct': len({x['event_id'] for x in ev}), 'first': ev[0]['event_id']},"
                    " 'corvane': {'n': len(tk), 'distinct': len({t['id'] for t in tk}), 'first': tk[0]['id']}, 'good': len(good), 'bad': len(bad)}))")


# --- core -------------------------------------------------------------------------------------------------

def part_tests(e: base.Env) -> str | None:
    p = e.run("-m", "pytest", *TESTS, "-q", "-p", "no:cacheprovider", timeout=900)
    return None if p.returncode == 0 else f"the tests fail ({base.last(p)})"


def part_load(e: base.Env) -> str | None:
    return base.part_load(e)


def part_profiles(e: base.Env) -> str | None:
    for name in ("corvane", "carrier"):
        f = e.root / PROFILES / f"{name}.toml"
        if not f.is_file():
            return f"deliverables/support/profiles/{name}.toml is not there (uv run python -m app.reuse init)"
        p = reuse(e, "profile", name)
        last = p.stdout.strip().splitlines()[-1] if p.stdout.strip() else ""
        if p.returncode != 0 or not last.startswith(f"PASS reuse-profile: {name}: 26 settings"):
            return f"the profile {name} does not pass: {last or base.last(p)}"
        if not re.search(r"^setting\s{2,}value\s{2,}check$", p.stdout, re.M) or not clean(p.stdout, p.stderr):
            return "`reuse profile` should print a table with the header row setting, value, check, no trailing space and no raw value"
    same = probe(e, "from pathlib import Path\nfrom app.reuse import profile\n"
                    "print(json.dumps(profile.load(Path('deliverables/support/profiles/corvane.toml')) == profile.from_code()))")
    if same is not True:
        return "corvane.toml should say what the connector's own code says (uv run python -m app.reuse init writes it)"
    d = Path(tempfile.mkdtemp(prefix="variant-", dir=e.tmp))
    (d / PROFILES).mkdir(parents=True)
    (d / PROFILES / "carrier.toml").write_text((e.root / "app" / "reuse" / "carrier.template.toml").read_text(encoding="utf-8"), encoding="utf-8")
    p = reuse(e, "profile", "carrier", cwd=d)
    if p.returncode != 1 or "FAIL reuse-profile: carrier has 16 blank settings" not in p.stdout:
        return f"the starter for the second source should fail with exactly 16 blank settings ({base.last(p)})"
    return None


def part_contract(e: base.Env) -> str | None:
    p = e.run("-m", "pytest", CONTRACT, "--tb=no", "-p", "no:cacheprovider", timeout=600)
    if p.returncode != 0 or not re.search(r"\b12 passed\b", p.stdout):
        return f"the contract should pass for both sources, 12 cases ({base.last(p)})"
    return None


def count_of(text: str, label: str) -> int | None:
    m = re.search(rf"^\s*{label}\s+(\d+)\b", text, re.M)
    return int(m.group(1)) if m else None


def part_run(e: base.Env) -> str | None:
    s = seeds(e)
    if s is None:
        return "the seeded sources could not be counted"
    for name in ("corvane", "carrier"):
        want = s[name]
        p = reuse(e, "run", name, timeout=240)
        out = p.stdout
        if p.returncode != 0 or "numbers add up: yes" not in out or not clean(out, p.stderr):
            return f"`reuse run {name}` should end with 'numbers add up: yes' ({base.last(p)})"
        got = (count_of(out, "source_count"), count_of(out, "mapped"), count_of(out, "repeats"), count_of(out, "held"))
        expect = (want["n"], want["distinct"], want["n"] - want["distinct"], 0)
        if got != expect:
            return f"`reuse run {name}` counted (source, mapped, repeats, held) {got}; the seeded source has {expect}"
        pages = re.search(r"pages (\d+), retries (\d+)", out)
        if not pages or int(pages.group(1)) != math.ceil(want["n"] / PAGE) or pages.group(2) != "0":
            return f"`reuse run {name}` should read {math.ceil(want['n'] / PAGE)} pages with no retry"
        if f"first record   {want['first']}" not in out:
            return f"`reuse run {name}` should print the first record {want['first']}"
    carrier = reuse(e, "run", "carrier").stdout
    if "modified 2026-11-14T07:00:00Z" not in carrier:
        return "the carrier's first time (2026-11-14T15:00:00+08:00) should be written in UTC as 2026-11-14T07:00:00Z"
    return None


def part_inventory(e: base.Env) -> str | None:
    p = reuse(e, "inventory")
    out = p.stdout
    if p.returncode != 0 or not clean(out, p.stderr):
        return f"`reuse inventory` does not run cleanly ({base.last(p)})"
    for header in (r"shared code\s{2,}where\s{2,}why it can be shared", r"setting\s{2,}corvane\s{2,}carrier\s{2,}same or differs",
                   r"item\s{2,}kind\s{2,}why"):
        if not re.search(rf"^{header}$", out, re.M):
            return "`reuse inventory` should print three tables, each with its header row: shared code, setting, item"
    n = len(re.findall(r"\s{2,}differs$", out, re.M))
    m = re.search(r"26 profile settings \((\d+) differ\)", out)
    if not m or int(m.group(1)) != n:
        return "the number of settings that differ in the last line should equal the rows marked differs"
    kinds = re.findall(r"^\S.*?\s{2,}(platform gap|customer-specific|reusable, not yet)\s{2,}", out, re.M)
    if len(kinds) != 5 or kinds.count("platform gap") != 2:
        return f"the third table should list 2 platform gaps, 2 customer-specific items and 1 reusable item ({kinds})"
    return None


def part_evidence(e: base.Env) -> str | None:
    s = seeds(e)
    f = e.json_of("funnel")
    if s is None or f is None:
        return "the funnel or the seeded sources could not be read"
    p = reuse(e, "evidence")
    out = p.stdout
    if p.returncode != 0 or not clean(out, p.stderr):
        return f"`reuse evidence` does not run cleanly ({base.last(p)})"
    if not re.search(r"^friction\s{2,}count\s{2,}out of\s{2,}counted in$", out, re.M):
        return "`reuse evidence` should print a table with the header row friction, count, out of, counted in"

    def row(label: str):
        m = re.search(rf"^{label}\s{{2,}}(\d+)\s{{2,}}(\d+)\s{{2,}}\S", out, re.M)
        return (int(m.group(1)), int(m.group(2))) if m else None
    if row("shown runs that gave no draft") != (f["no_draft_log"], f["served"]):
        return f"the no-draft count should equal the funnel's ({f['no_draft_log']} of {f['served']}); found {row('shown runs that gave no draft')}"
    reasons = [(int(a), int(b)) for a, b in re.findall(r"^  \S.*?\s{2,}(\d+)\s{2,}(\d+)\s{2,}app\.release_runs, reason$", out, re.M)]
    if not reasons or sum(a for a, _ in reasons) != f["no_draft_log"] or any(b != f["no_draft_log"] for _, b in reasons):
        return f"the reasons should add up to the {f['no_draft_log']} runs with no draft ({reasons})"
    data = json.loads((e.root / "app" / "adoption" / "sessions.json").read_text(encoding="utf-8"))
    names = [[ev[1] for ev in sess["events"]] for sess in data["sessions"]]
    want = {"drafts opened, then discarded": (sum(n.count("draft_discarded") for n in names), sum(n.count("assist_opened") for n in names)),
            "sessions where the evidence panel was opened": (sum("evidence_clicked" in n for n in names), len(names)),
            "tickets the connector held back": (s["bad"], s["good"] + s["bad"])}
    for label, expected in want.items():
        if row(label) != expected:
            return f"'{label}' should be {expected[0]} of {expected[1]} (counted from the recorded file and the seeded source); found {row(label)}"
    if row("shown runs answered from the fallback") is None or row("connector settings that differ between two sources") != (17, 26):
        return "the rows for the fallback and for the settings that differ (17 of 26) should be printed"
    for line in ("Three engagements' worth is not available: this lab has one.", "none are kept in this copy of the lab",
                 "It finds problems; it is not a rate for the whole team."):
        if line not in out:
            return f"`reuse evidence` should say what is thin: '{line}'"
    d = Path(tempfile.mkdtemp(prefix="variant-", dir=e.tmp))
    q = reuse(e, "evidence", cwd=d)
    if q.returncode != 0 or "needs both profiles" not in q.stdout or "differ between two sources" in q.stdout:
        return "without the two profiles the evidence should still print and say the settings row needs them"
    return None


# --- optional ---------------------------------------------------------------------------------------------

def part_proposal(e: base.Env) -> str | None:
    f = e.root / SUPPORT / "product-proposal.md"
    if not f.is_file():
        return "deliverables/support/product-proposal.md is not there (uv run fde doc new product-proposal support)"
    text = f.read_text(encoding="utf-8")
    spec = docs.load_spec("support", "product-proposal")
    res = docs.check_text(spec, text)
    if not res.ok:
        return "; ".join(res.problems)
    if docs.check_text(spec, text + BLAME).ok:
        return "a proposal with blame wording should fail its check"
    if not re.search(r"\b\d+ of \d+\b", base.section(text, "Problem")):
        return "the section 'Problem' needs at least one count written as N of M"
    if not re.search(r"\bnot known\b|\bno data\b|\bnot available\b|\bnobody\b", base.section(text, "Who else has it"), re.I):
        return "the section 'Who else has it' should say what is not known"
    if not re.search(r"\b\d{4}-\d{2}-\d{2}\b", base.section(text, "Review date")):
        return "the section 'Review date' needs a date written as YYYY-MM-DD"
    p = reuse(e, "checkpoint")
    if p.returncode != 0 or not p.stdout.strip().splitlines()[-1].startswith("PASS reuse-checkpoint:"):
        return f"`reuse checkpoint` should list the memo as present and passing ({base.last(p)})"
    if not re.search(r"^piece\s{2,}module\s{2,}file\s{2,}status\s{2,}note$", p.stdout, re.M) or not clean(p.stdout, p.stderr):
        return "`reuse checkpoint` should print a table with the header row piece, module, file, status, note"
    return None


def run_wording(root: Path) -> int:
    """The refusals of the proposal check, shown on copies of the reference proposal in a temp folder. Needs no service and writes nothing but there."""
    final = FINAL["wording"]
    src = root / SUPPORT / "product-proposal.md"
    if not src.is_file():
        print(f"SKIP {final}: there is no {SUPPORT / 'product-proposal.md'} in {root}")
        return 2
    spec = docs.load_spec("support", "product-proposal")
    text = src.read_text(encoding="utf-8")
    failed = []
    with tempfile.TemporaryDirectory(prefix="wording-") as tmp:
        base_copy = Path(tmp) / "reference.md"
        base_copy.write_text(text, encoding="utf-8")
        ref = docs.check_text(spec, base_copy.read_text(encoding="utf-8"))
        if ref.ok:
            print("PASS reference: the reference proposal passes its check")
        else:
            failed.append("reference")
            print(f"FAIL reference: {'; '.join(ref.problems)}")
        for i, (name, extra, refusal) in enumerate(WORDING_CASES):
            copy = Path(tmp) / f"variant-{i}.md"
            copy.write_text(text + extra, encoding="utf-8")
            res = docs.check_text(spec, copy.read_text(encoding="utf-8"))
            if res.ok or refusal not in res.problems:
                failed.append(name)
                print(f"FAIL {name}: expected the refusal '{refusal}', got {res.problems or 'a pass'}")
            else:
                print(f"PASS {name}: refused with '{refusal}'")
    if failed:
        print(f"FAIL {final}: not yet right: {', '.join(failed)}")
        return 1
    print(f"PASS {final}")
    return 0


GROUPS = {
    "core": [("tests", part_tests), ("load", part_load), ("profiles", part_profiles), ("contract", part_contract), ("run", part_run),
             ("inventory", part_inventory), ("evidence", part_evidence)],
    "proposal": [("proposal", part_proposal)],
}
NEEDS = ("postgres", "ticketing", "carrier", "model")
START_HINT = {"ticketing": "make m22-mocks", "carrier": "make m22-mocks", "model": "make m22-mocks", "postgres": "make db-up"}


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(add_help=False)
    ap.add_argument("which", nargs="?", default="core")
    ap.add_argument("--root", default=str(ROOT))
    try:
        a = ap.parse_args(argv)
    except SystemExit:
        print("SKIP m22-reuse: usage: check_m22.py [core|proposal] [--root DIR]")
        return 2
    which, root = a.which, Path(a.root).resolve()
    if which == "wording":
        return run_wording(root)
    if which not in GROUPS:
        print("SKIP m22-reuse: use core, proposal or wording")
        return 2
    final = FINAL[which]
    down = [s for s in NEEDS if not services.reachable(s)]
    if down:
        print(f"SKIP {final}: not running: " + ", ".join(f"{s} (start it with: {START_HINT[s]})" for s in down))
        return 2
    if services.reachable("app"):
        print(f"SKIP {final}: port {base.APP_PORT} is in use. Stop the page first (Ctrl+C in its terminal): the check starts its own copy")
        return 2
    if not (root / "app" / "reuse").is_dir():
        print(f"SKIP {final}: there is no app/reuse in {root}")
        return 2
    e = base.Env(root)
    failed = []
    try:
        services.send_fault("carrier", "off")
        if not e.prepare():
            print(f"SKIP {final}: the tables could not be created or the tickets could not be synced")
            return 2
        todo = list(GROUPS[which])
        if todo and todo[0][0] == "tests":
            # The tests first, then everything is emptied again, so the counts the later parts read are those of the loaded observation only
            # (the order the learner leaves things in: tests, then the app started, then the load and the counts).
            name, fn = todo.pop(0)
            problem = fn(e)
            if problem:
                failed.append(name)
                print(f"FAIL {name}: {problem}")
            else:
                print(f"PASS {name}")
            if not e.prepare():
                print(f"SKIP {final}: the tables could not be emptied again after the tests")
                return 2
        if not e.start_app():
            print(f"SKIP {final}: the page did not start on port {base.APP_PORT}")
            return 2
        for name, fn in todo:
            problem = fn(e)
            if problem:
                failed.append(name)
                print(f"FAIL {name}: {problem}")
            else:
                print(f"PASS {name}")
    finally:
        e.stop_app()
        e.sandbox("POST", "/_lab/reset")
        services.send_fault("ticketing", "off")
        services.send_fault("carrier", "off")
        services.send_fault("model", "off")
        if not e.restore():                    # the data as the learner's path left it: migrate, sync, load (stage, switches, access, sessions, runs)
            print(base.restore_note(22))
    if failed:
        print(f"FAIL {final}: not yet right: {', '.join(failed)}")
        return 1
    print(f"PASS {final}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
