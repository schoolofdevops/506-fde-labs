"""Check the module 21 work.

Usage: uv run python scripts/check_m21.py [core|plan|grant] [--root DIR]   (default: core)

core    tests      the module's tests pass (can a role run a step, the runbook and the permission table, the ownership table and the pack)
        load       the observation loads on the real page and the practice weeks load (21 sessions, 560 cases)
        runbook    deliverables/support/runbook.md passes `fde doc check runbook support`, reads into steps, covers the ten jobs (health, refresh,
                   report, errors, recover, switch off, switch on, revoke, funnel, rollback) and names a Corvane person as owner; a copy with
                   blame wording fails
        drill      the starting runbook gives exactly four problems (the owner, step 3, step 6, no rollback step) and the failure it stages is
                   put back; then the reverse demo on your runbook passes every step as Kenji, the staged failure is recovered by the runbook's
                   own steps, generation, the release stage and Joel's access are as they were, and the result file matches the runbook
        ownership  deliverables/support/ownership.toml prints and passes; the starting rows fail with the two vendor names; a table with an
                   alert owner that differs from the alert message, or a missing row, fails
        pack       the three required items are present, every other item is listed as present or missing as its file says, copies match, a
                   drill result for another version of the runbook does not count
plan    (optional) deliverables/support/drill-plan.md and handover-note.md pass their checks and the pack lists the note as present
grant   (optional) step 6 as the vendor wrote it passes the drill with one narrow grant for Kenji and fails without it; a wildcard grant is refused;
                   the vendor engineer passes the original step

The core check needs the lab database (5460), the sandbox ticketing API (8610) and the model endpoint (8613). It starts its own copy of the
page on port 8600 (so 8600 must be free), EMPTIES the approvals, the audit records, the notes, the usage events, the release runs, the stored
sessions and the practice cases, and reloads the plans and articles (never the customer's data). The drill stages the incident of module 17 and
puts everything back. Your own files under deliverables/ are read, never changed (the drill writes drill-result.json). Exit 0 pass, 1 fail,
2 cannot tell. The last line is PASS m21-..., FAIL m21-...: ... or SKIP m21-...: ...
--root DIR checks the app in DIR/app (and the documents in DIR/deliverables) instead of this folder.
"""
from __future__ import annotations

import argparse
import hashlib
import json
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

FINAL = {"core": "m21-handover", "plan": "m21-plan", "grant": "m21-grant"}
TESTS = ("app/tests/test_handover_rules.py", "app/tests/test_handover_runbook.py", "app/tests/test_handover_ownership.py")
REFERENCE = ROOT.parent / "m21" / "solution"
STARTER_RUNBOOK = ROOT / "packs" / "support" / "docs" / "runbook.template.md"
SUPPORT = Path("deliverables") / "support"
BLAME = "\n\nThe administrator was careless.\n"
TICKET = "TKT-48213"


def fingerprint(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:12]


def drill_in(e: base.Env, runbook_text: str, *args: str, grants: str | None = None, timeout: int = 900) -> subprocess.CompletedProcess:
    """Run the drill on a runbook of our own in a folder of our own (the learner's files are never touched)."""
    d = Path(tempfile.mkdtemp(prefix="variant-", dir=e.tmp))
    (d / SUPPORT).mkdir(parents=True)
    (d / SUPPORT / "runbook.md").write_text(runbook_text, encoding="utf-8")
    if grants is not None:
        (d / SUPPORT / "grants.toml").write_text(grants, encoding="utf-8")
    return subprocess.run([sys.executable, "-m", "app.handover", "drill", *args], cwd=d, env=e.env, capture_output=True, text=True, timeout=timeout)


def probe(e: base.Env, code: str):
    p = e.run("-c", "import json\n" + code)
    try:
        return json.loads(p.stdout) if p.returncode == 0 else None
    except ValueError:
        return None


def row_of(text: str, label: str) -> str | None:
    m = re.search(rf"^{re.escape(label)}\s{{2,}}(.+?)\s*$", text, re.M)
    return m.group(1) if m else None


def no_trailing_space(text: str) -> bool:
    return text.endswith("\n") and all(l == l.rstrip() for l in text.splitlines())


# --- core -------------------------------------------------------------------------------------------------

def part_tests(e: base.Env) -> str | None:
    p = e.run("-m", "pytest", *TESTS, "-q", "-p", "no:cacheprovider", timeout=600)
    return None if p.returncode == 0 else f"the tests fail ({base.last(p)})"


def part_load(e: base.Env) -> str | None:
    return base.part_load(e)


def part_runbook(e: base.Env) -> str | None:
    f = e.root / SUPPORT / "runbook.md"
    if not f.is_file():
        return "deliverables/support/runbook.md is not there (uv run fde doc new runbook support)"
    text = f.read_text(encoding="utf-8")
    spec = docs.load_spec("support", "runbook")
    res = docs.check_text(spec, text)
    if not res.ok:
        return "; ".join(res.problems)
    if docs.check_text(spec, text + BLAME).ok:
        return "a runbook with blame wording should fail its check"
    found = probe(e, "from pathlib import Path\nfrom app.handover import runbook, perms\n"
                     "rb = runbook.parse(Path('deliverables/support/runbook.md').read_text(encoding='utf-8'))\n"
                     "print(json.dumps({'owner': rb.owner, 'steps': len(rb.steps), 'missing': runbook.missing_topics(rb), 'problems': list(rb.problems),"
                     " 'customer': rb.owner in perms.CUSTOMER_PEOPLE}))")
    if found is None:
        return "the runbook could not be read into steps"
    if found["problems"]:
        return "; ".join(found["problems"])
    if found["missing"]:
        return f"no step for {', '.join(found['missing'])}: the runbook must cover health, refresh, report, errors, recover, switch-off, switch-on, revoke, funnel and rollback"
    if not found["customer"]:
        return f"the owner is '{found['owner']}': name a Corvane person under '## Owner'"
    return None


STARTER_PROBLEMS = ("the runbook's owner is dmitri, a Quillstone person", "step 3: no such command: app.observe summary",
                    "step 6: app.release traffic is for the vendor_engineer role, and this step is run as admin",
                    "no step for rollback")


def part_drill(e: base.Env) -> str | None:
    f = e.root / SUPPORT / "runbook.md"
    if not f.is_file() or not STARTER_RUNBOOK.is_file():
        return "deliverables/support/runbook.md is not there (uv run fde doc new runbook support)"
    ref = (REFERENCE / SUPPORT / "runbook.md")
    status0 = e.run("-m", "app.release", "status")
    stage0 = row_of(status0.stdout, "stage")
    # 1. the starting runbook: exactly four problems, each said in words
    p = drill_in(e, STARTER_RUNBOOK.read_text(encoding="utf-8"))
    out = p.stdout
    if p.returncode != 1 or "FAIL handover-drill: 4 problems" not in out or not all(s in out for s in STARTER_PROBLEMS):
        return f"the starting runbook should give exactly four problems (the owner, step 3, step 6, no rollback step); the drill ended: {base.last(p)}"
    if "Traceback" in out + p.stderr or "{" in out:
        return "the drill printed a raw Python value or a traceback"
    # 2. the pure variants: no rollback step, a vendor owner
    v = probe(e, "import re\nfrom pathlib import Path\nfrom app.handover import runbook, drill\n"
                 f"text = Path({str(ref)!r}).read_text(encoding='utf-8')\n"
                 "cut = re.sub(r'### Step 11\\..*?(?=## Escalation routes)', '', text, flags=re.S)\n"
                 "print(json.dumps({'missing': runbook.missing_topics(runbook.parse(cut)), 'ref': runbook.missing_topics(runbook.parse(text)),"
                 " 'owner': drill.owner_problem('dmitri'), 'ok': drill.owner_problem('kenji')}))")
    if v is None or v["missing"] != ["rollback"] or v["ref"] or not str(v["owner"]).startswith("the runbook's owner is dmitri, a Quillstone person") or v["ok"]:
        return f"a runbook without the rollback step, or with a vendor owner, should be found ({v})"
    # 3. the reverse demo on the learner's runbook
    p = e.run("-m", "app.handover", "drill", timeout=1200)
    out = p.stdout
    lines = out.strip().splitlines()
    if p.returncode != 0 or not lines or not lines[-1].startswith("PASS handover-drill: kenji ran "):
        problems = re.findall(r"^\s+\d+\. (.+)$", out, re.M)
        return "the reverse demo does not pass: " + ("; ".join(problems[:3]) if problems else base.last(p))
    n = len(re.findall(r"^Step \d+ of \d+:", out, re.M))
    if f"{n} of {n} steps" not in lines[-1] or len(re.findall(r"^  result\s+PASS", out, re.M)) != n:
        return "every step should print PASS"
    for must in ("Before this step the vendor stages the failure", "Put back after the drill:"):
        if must not in out:
            return f"the drill should print '{must}'"
    if "Traceback" in out or "{" in out or not no_trailing_space(out):
        return "the drill printed a raw Python value, a traceback or a trailing space"
    try:
        result = json.loads((e.root / SUPPORT / "drill-result.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return "the drill wrote no readable drill-result.json"
    if result.get("passed") is not True or result.get("runbook") != fingerprint(f.read_text(encoding="utf-8")) or result.get("steps") != n:
        return "drill-result.json does not match this runbook"
    # 4. what the drill put back
    gen = e.run("-m", "app.ai", "switches")
    if row_of(gen.stdout, "GENERATION_ENABLED") != "on":
        return "generation was left off after the drill"
    status = e.run("-m", "app.release", "status")
    if row_of(status.stdout, "stage") != stage0:
        return f"the release stage was left as {row_of(status.stdout, 'stage')}; it was {stage0} before the drill"
    inc = e.run("-m", "app.incident", "status")
    listed, oldest = row_of(inc.stdout, "ticketing list read"), row_of(inc.stdout, "oldest saved copy") or ""
    m = re.match(r"(\d+) minutes", oldest)
    if inc.returncode != 0 or listed is None or "429" in listed or not m or int(m.group(1)) > 60:
        return f"the staged failure was not recovered (list read: {listed}, oldest copy: {oldest})"
    if e.run("-m", "app.observe", "request", TICKET, "--as", "joel").returncode != 0:
        return "Joel's access was left revoked after the drill"
    return None


def part_ownership(e: base.Env) -> str | None:
    f = e.root / SUPPORT / "ownership.toml"
    if not f.is_file():
        return "deliverables/support/ownership.toml is not there (uv run python -m app.handover init)"
    p = e.run("-m", "app.handover", "owners")
    if p.returncode != 0 or not p.stdout.strip().splitlines()[-1].startswith("PASS handover-owners"):
        found = re.findall(r"^problem: (.+)$", p.stdout, re.M)
        return "the ownership table does not pass: " + ("; ".join(found[:3]) if found else base.last(p))
    if not re.search(r"^thing\s{2,}kind\s{2,}owner\s{2,}backup\s{2,}reached$", p.stdout, re.M) or not no_trailing_space(p.stdout) or "{" in p.stdout:
        return "`handover owners` should print a table with the header row thing, kind, owner, backup, reached, no trailing space and no raw value"
    default = (e.root / "app" / "handover" / "ownership.default.toml").read_text(encoding="utf-8")
    one = e.tmp / "owners-default.toml"
    one.write_text(default, encoding="utf-8")
    p = e.run("-m", "app.handover", "owners", "--file", str(one))
    if p.returncode != 1 or "FAIL handover-owners: 2 problems" not in p.stdout or p.stdout.count("works for Quillstone") != 2:
        return f"the starting rows should give exactly two problems, both a Quillstone person ({base.last(p)})"
    odd = e.tmp / "owners-odd.toml"
    odd.write_text(default.replace('owner = "anjali"\nbackup = "kenji"\nreached = "support leads chat channel, then her desk line"\n\n[[thing]]\nname = "GENERATION',
                                   'owner = "tomas"\nbackup = "kenji"\nreached = "support leads chat channel, then her desk line"\n\n[[thing]]\nname = "GENERATION', 1)
                   .replace('name = "runbook"', 'name = "a runbook"'), encoding="utf-8")
    p = e.run("-m", "app.handover", "owners", "--file", str(odd))
    if "latency alert: the alert message names anjali as owner and the table says tomas" not in p.stdout or "runbook: the application has it" not in p.stdout:
        return "a changed alert owner and a missing row should each be named"
    return None


def part_pack(e: base.Env) -> str | None:
    p = e.run("-m", "app.handover", "pack")
    if p.returncode != 0 or not p.stdout.strip().splitlines()[-1].startswith("PASS handover-pack:"):
        return f"`handover pack` does not pass ({base.last(p)})"
    if not re.search(r"^item\s{2,}module\s{2,}file\s{2,}status\s{2,}note$", p.stdout, re.M) or not no_trailing_space(p.stdout):
        return "`handover pack` should print a table with the header row item, module, file, status, note and no trailing space"
    pack_dir = e.root / SUPPORT / "handover-pack"
    if not (pack_dir / "index.md").is_file() or "| item | module | file | status | note |" not in (pack_dir / "index.md").read_text(encoding="utf-8"):
        return "the pack has no index.md with a header row"
    for label in ("runbook", "ownership table", "reverse demo result"):
        status = re.search(rf"^{re.escape(label)}\s{{2,}}\S.*?\s{{2,}}\S+\s{{2,}}(present|missing)\b", p.stdout, re.M)
        if not status or status.group(1) != "present":
            return f"the required item '{label}' should be present"
    for name in ("adr.md", "pir.md", "rollout-plan.md", "adoption-report.md", "recommendation.md"):
        there = (e.root / SUPPORT / name).is_file()
        copied = (pack_dir / name).is_file()
        listed = re.search(rf"^.*\b{re.escape(name)}\s{{2,}}(present|missing)\b", p.stdout, re.M)
        if not listed:
            return f"the pack does not list {name}"
        if not there and (listed.group(1) != "missing" or copied):
            return f"{name} does not exist, so the pack should list it as missing and not copy it"
    for name in ("runbook.md", "ownership.toml", "drill-result.json"):
        if (pack_dir / name).read_bytes() != (e.root / SUPPORT / name).read_bytes():
            return f"the copy of {name} in the pack differs from the file"
    # a drill result for another version of the runbook does not count
    d = Path(tempfile.mkdtemp(prefix="variant-", dir=e.tmp))
    (d / SUPPORT).mkdir(parents=True)
    for name in ("runbook.md", "ownership.toml", "drill-result.json"):
        (d / SUPPORT / name).write_bytes((e.root / SUPPORT / name).read_bytes())
    (d / SUPPORT / "runbook.md").write_text((e.root / SUPPORT / "runbook.md").read_text(encoding="utf-8") + "\n", encoding="utf-8")
    q = subprocess.run([sys.executable, "-m", "app.handover", "pack"], cwd=d, env=e.env, capture_output=True, text=True, timeout=120)
    if q.returncode != 1 or "another version of the runbook" not in q.stdout:
        return "a drill result for another version of the runbook should not count, and the pack should say so"
    return None


# --- optional ---------------------------------------------------------------------------------------------

def part_plan(e: base.Env) -> str | None:
    for kind, name in (("drill-plan", "drill-plan.md"), ("handover-note", "handover-note.md")):
        f = e.root / SUPPORT / name
        if not f.is_file():
            return f"deliverables/support/{name} is not there (uv run fde doc new {kind} support)"
        text = f.read_text(encoding="utf-8")
        spec = docs.load_spec("support", kind)
        res = docs.check_text(spec, text)
        if not res.ok:
            return f"{name}: " + "; ".join(res.problems)
        if docs.check_text(spec, text + BLAME).ok:
            return f"{name} with blame wording should fail its check"
        if not re.search(r"\b\d{4}-\d{2}-\d{2}\b", base.section(text, "Review date")):
            return f"{name}: the section 'Review date' needs a date written as YYYY-MM-DD"
    if not re.search(r"\b(approve|ongoing|recurring|cost)", base.section((e.root / SUPPORT / "handover-note.md").read_text(encoding="utf-8"), "Ongoing costs"), re.I):
        return "the section 'Ongoing costs' of the handover note should say what the recurring cost is and who approves it"
    p = e.run("-m", "app.handover", "pack")
    if not re.search(r"^handover note \(optional\)\s{2,}module 21\s{2,}handover-note\.md\s{2,}present\b", p.stdout, re.M):
        return "the pack should list the handover note as present"
    return None


def part_grant(e: base.Env) -> str | None:
    ref = (REFERENCE / SUPPORT / "runbook.md").read_text(encoding="utf-8")
    grants = (REFERENCE / "optional" / "grants.toml").read_text(encoding="utf-8")
    vendor_step = ("### Step 6. See what analysts are shown\n\n- topic: pages\n- run: uv run python -m app.release traffic --as tomas\n"
                   "- expect: pages opened as tomas\n- if it fails: check that generation is on and that the stage is not replay.\n\n")
    text, n = re.subn(r"### Step 6\..*?(?=### Step 7\.)", lambda _: vendor_step, ref, flags=re.S)
    if n != 1:
        return "the reference runbook has no step 6 to swap"
    v = probe(e, "from app.handover import perms, rules, runbook\n"
                 f"rb = runbook.parse({text!r})\n"
                 f"g, problems = perms.load_grants({grants!r})\n"
                 "step = next(s for s in rb.steps if s.n == 6)\n"
                 "wild, wild_problems = perms.load_grants('[[grant]]\\nuser = \"kenji\"\\ncommand = \"app.release *\"\\napproved_by = \"farah\"\\nreason = \"all\"\\n')\n"
                 "print(json.dumps({'without': rules.refusal(step, 'admin'), 'with': rules.refusal(step, 'admin', perms.grants_for(g, 'kenji')),"
                 " 'problems': problems, 'wild': len(wild), 'wild_problems': wild_problems}))")
    if v is None or not v["without"] or v["with"] is not None or v["problems"] or v["wild"] != 0 or not v["wild_problems"]:
        return f"the vendor's step 6 should be refused without the grant, allowed with it, and a wildcard grant refused ({v})"
    p = drill_in(e, text, grants=grants)
    if p.returncode != 0 or "PASS handover-drill: kenji ran" not in p.stdout:
        return f"with the grant the drill should pass as kenji ({base.last(p)})"
    p = drill_in(e, text, "--as", "dmitri")
    if p.returncode != 0 or "PASS handover-drill: dmitri ran" not in p.stdout:
        return f"the vendor engineer should pass the original step 6 ({base.last(p)})"
    return None


GROUPS = {
    "core": [("tests", part_tests), ("load", part_load), ("runbook", part_runbook), ("drill", part_drill), ("ownership", part_ownership), ("pack", part_pack)],
    "plan": [("plan", part_plan)],
    "grant": [("load", part_load), ("grant", part_grant)],
}
NEEDS = ("postgres", "ticketing", "model")
START_HINT = {"ticketing": "make m21-mocks", "model": "make m21-mocks", "postgres": "make db-up"}


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(add_help=False)
    ap.add_argument("which", nargs="?", default="core")
    ap.add_argument("--root", default=str(ROOT))
    try:
        a = ap.parse_args(argv)
    except SystemExit:
        print("SKIP m21-handover: usage: check_m21.py [core|plan|grant] [--root DIR]")
        return 2
    which, root = a.which, Path(a.root).resolve()
    if which not in GROUPS:
        print("SKIP m21-handover: use core, plan or grant")
        return 2
    final = FINAL[which]
    down = [s for s in NEEDS if not services.reachable(s)]
    if down:
        print(f"SKIP {final}: not running: " + ", ".join(f"{s} (start it with: {START_HINT[s]})" for s in down))
        return 2
    if services.reachable("app"):
        print(f"SKIP {final}: port {base.APP_PORT} is in use. Stop the page first (Ctrl+C in its terminal): the check starts its own copy")
        return 2
    if not (root / "app" / "handover").is_dir():
        print(f"SKIP {final}: there is no app/handover in {root}")
        return 2
    e = base.Env(root)
    failed = []
    try:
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
        services.send_fault("model", "off")
        if not e.restore():                    # the data as the learner's path left it: migrate, sync, load (stage, switches, access, sessions, runs)
            print(base.restore_note(21))
    if failed:
        print(f"FAIL {final}: not yet right: {', '.join(failed)}")
        return 1
    print(f"PASS {final}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
