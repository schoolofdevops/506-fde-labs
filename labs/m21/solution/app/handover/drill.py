"""The reverse demo: the customer's administrator runs the system from the runbook, and the vendor only watches.

`run` plays the administrator. It reads deliverables/support/runbook.md and runs each step exactly as written, as a list of words with no
shell, with the administrator's role. A step passes when the command exits 0 and the text after `expect:` is in what it printed. A step
that names a command the application does not have, needs a role the administrator does not hold, or points at another machine's file
fails before it is run, and the sentence says why. Before the first step whose topic is `errors` the vendor stages a failure (that is not
a runbook step: it is what makes the drill a test). At the end the drill puts back what it changed and writes drill-result.json.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import psycopg

from ..ai import switches
from ..connector import store as ticket_store
from ..identity import PRINCIPALS
from ..release import state
from ..settings import Settings
from . import access, pack, perms, rules, runbook

BASE = Path("deliverables") / "support"
TIMEOUT_SECONDS = 900
ADMIN_USER = "kenji"


def role_of(user: str) -> str | None:
    if user in PRINCIPALS:
        return PRINCIPALS[user][1]
    return perms.ROLE_OF_VENDOR_PERSON.get(user)


def last_line(text: str) -> str:
    return ((text.strip().splitlines() or ["no output"])[-1])[:110]


def execute(line: str, user: str) -> tuple[subprocess.CompletedProcess | None, str]:
    args = perms.argv(line, sys.executable)
    env = {**os.environ, "USER": user, "PYTHONDONTWRITEBYTECODE": "1"}
    try:
        return subprocess.run(args, capture_output=True, text=True, env=env, timeout=TIMEOUT_SECONDS), ""
    except subprocess.TimeoutExpired:
        return None, "did not finish in 15 minutes"


def say(label: str, text: str) -> None:
    print(f"  {label:<13}{text}")


def stage_failure(user: str) -> str | None:
    """The vendor stages the incident of module 17. None when it worked, otherwise one sentence."""
    p, why = execute("uv run python -m app.incident inject", user)
    if p is None:
        return f"could not stage the failure: {why}"
    if p.returncode != 0:
        return f"could not stage the failure: {last_line(p.stdout + p.stderr)}"
    return None


def owner_problem(owner: str) -> str | None:
    if not owner:
        return "the runbook has no owner: name one Corvane person under '## Owner'"
    if owner in perms.VENDOR_PEOPLE:
        return f"the runbook's owner is {owner}, a Quillstone person: name a Corvane person"
    if owner not in perms.CUSTOMER_PEOPLE:
        return f"the runbook's owner, {owner}, is not a known Corvane person"
    return None


def plural(n: int, word: str) -> str:
    return f"{n} {word}{'' if n == 1 else 's'}"


def run(user: str, root: Path = Path(".")) -> int:
    path = root / BASE / "runbook.md"
    if not path.is_file():
        print("SKIP handover: deliverables/support/runbook.md is not there. Create it with: uv run fde doc new runbook support", file=sys.stderr)
        return 2
    role = role_of(user)
    if role is None:
        print(f"SKIP handover: {user} is not a known user. Use kenji (the administrator) or dmitri (the vendor's engineer)", file=sys.stderr)
        return 2
    cfg = Settings.from_env()
    try:
        conn = ticket_store.connect(cfg.db_dsn)
    except psycopg.OperationalError:
        print("SKIP handover: the database is not reachable on 127.0.0.1:5460. Start it with: make db-up", file=sys.stderr)
        return 2
    text = path.read_text(encoding="utf-8")
    rb = runbook.parse(text)
    grants, grant_problems = (), []
    grants_file = root / BASE / "grants.toml"
    if grants_file.is_file():
        grants, grant_problems = perms.load_grants(grants_file.read_text(encoding="utf-8"))
    mine = perms.grants_for(grants, user)
    problems = list(rb.problems) + [f"grants file: {g}" for g in grant_problems]
    try:
        was_generation = switches.read(conn, cfg).generation
        control = state.control(conn)
        was_stage = control.stage if control.present else None
        conn.commit()
    except psycopg.Error:
        conn.rollback()
        was_generation, was_stage = True, None

    print(f"Reverse demo: {user} ({role}) runs the runbook deliverables/support/runbook.md")
    print("The vendor only watches. Each step is run as written, as a list of words with no shell.")
    print()
    say("owner", rb.owner or "(none)")
    why = owner_problem(rb.owner)
    if why:
        problems.append(why)
        say("result", f"FAIL {why}")
    print()

    results: list[tuple[str, str, str]] = []
    staged = recovered = False
    revoked: list[str] = []
    total = len(rb.steps)
    for i, step in enumerate(rb.steps, start=1):
        if step.topic == "errors" and not staged:
            print("Before this step the vendor stages the failure (this is not a runbook step): every list read answers 429 and the saved")
            print("copies are three hours old.")
            bad = stage_failure(user)
            if bad:
                problems.append(bad)
                print(f"  {bad}")
            staged = bad is None
            print()
        print(f"Step {step.n} of {total}: {step.title}" + (f"  [{step.topic}]" if step.topic else ""))
        say("runbook says", step.run or "(no command)")
        say("expects", step.expect or "(nothing written)")
        refused = rules.refusal(step, role, mine)
        if refused:
            problems.append(refused)
            say("result", f"FAIL {refused}")
            results.append((str(step.n), step.topic or "-", "FAIL"))
            print()
            continue
        if not step.expect.strip():
            msg = f"step {step.n}: there is no 'expect' line, so the drill cannot tell what success looks like"
            problems.append(msg)
            say("result", f"FAIL {msg}")
            results.append((str(step.n), step.topic or "-", "FAIL"))
            print()
            continue
        p, timeout_why = execute(step.run, user)
        if p is None:
            msg = f"step {step.n}: {timeout_why}"
            ok = False
        else:
            out = p.stdout + p.stderr
            if p.returncode != 0:
                msg, ok = f"step {step.n}: the command exited with {p.returncode}; last line: {last_line(out)}", False
            elif step.expect not in out:
                msg, ok = f"step {step.n}: the output does not contain '{step.expect}'; last line: {last_line(out)}", False
            else:
                msg, ok = "", True
        if ok:
            say("result", f"PASS the output has '{step.expect}'")
            cmd = perms.lookup(step.run)
            if cmd is not None and cmd.key == "app.handover revoke" and len(cmd.tokens) > 2:
                revoked.append(cmd.tokens[2])
            recovered = recovered or step.topic == "recover"
        else:
            problems.append(msg)
            say("result", f"FAIL {msg}")
        results.append((str(step.n), step.topic or "-", "PASS" if ok else "FAIL"))
        print()

    for topic in runbook.missing_topics(rb):
        msg = f"no step for {topic}: the runbook does not say how to do it, so the drill has nothing to run"
        problems.append(msg)
        results.append(("-", topic, "FAIL"))

    put_back: list[str] = []
    try:
        for name in dict.fromkeys(revoked):
            if access.restore(conn, name, ADMIN_USER):
                put_back.append(f"{name}'s access")
        if staged and not recovered:
            p, _ = execute("uv run python -m app.incident recover", user)
            put_back.append("the sync (the runbook did not recover it)" if p is not None and p.returncode == 0 else "NOTHING: the sync could not be recovered")
        if switches.read(conn, cfg).generation != was_generation:
            switches.set_row(conn, "GENERATION_ENABLED", "on" if was_generation else "off", ADMIN_USER)
            put_back.append(f"generation {'on' if was_generation else 'off'}")
        now = state.control(conn)
        if was_stage and now.present and now.stage != was_stage:
            state.set_stage(conn, was_stage, ADMIN_USER)
            put_back.append(f"release stage {was_stage}")
    finally:
        conn.close()
    print("Put back after the drill: " + (", ".join(put_back) if put_back else "nothing needed putting back"))
    print()

    print(f"{'step':<6}{'topic':<12}result")
    for n, topic, r in results:
        print(f"{n:<6}{topic:<12}{r}")
    print()
    if problems:
        print("Problems")
        for k, msg in enumerate(problems, start=1):
            print(f"  {k}. {msg}")
    passed = not problems
    (root / BASE / "drill-result.json").write_text(
        json.dumps({"as": user, "passed": passed, "problems": problems, "runbook": pack.fingerprint(text), "steps": total}, indent=2, sort_keys=True) + "\n",
        encoding="utf-8")
    if passed:
        print(f"PASS handover-drill: {user} ran {total} of {total} steps from the runbook as written")
        return 0
    print(f"FAIL handover-drill: {plural(len(problems), 'problem')}; {user} could not run the runbook as written")
    return 1
