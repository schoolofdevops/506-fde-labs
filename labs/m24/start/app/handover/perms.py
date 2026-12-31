"""Which role may run which command, and the narrow grants that add one exact command for one person. Pure: no database, no page.

The commands are the ones the runbook can name (`uv run python -m app.<module> <command> ...`). Roles are the ones in `app/identity.py`
(`admin` is Kenji) plus one for the vendor's own engineer, `vendor_engineer`, which only the drill's `--as dmitri` uses.
"""
from __future__ import annotations

import shlex
import tomllib
from dataclasses import dataclass

VENDOR_ROLE = "vendor_engineer"
ADMIN = ("admin", VENDOR_ROLE)     # the customer's administrator, and the vendor's engineer who may do whatever the administrator may
VENDOR = (VENDOR_ROLE,)            # only the vendor's engineer

CUSTOMER_PEOPLE = ("anjali", "tomas", "kenji", "farah", "meera", "joel")   # the people at Corvane who can be named in this lab
VENDOR_PEOPLE = ("dmitri", "quillstone", "vendor")                          # Quillstone: the vendor
ROLE_OF_VENDOR_PERSON = {"dmitri": VENDOR_ROLE}

COMMANDS: dict[str, tuple[str, ...]] = {
    "app.incident status": ADMIN, "app.incident recover": ADMIN, "app.incident timeline": ADMIN, "app.incident affected": ADMIN,
    "app.incident inject": VENDOR, "app.incident traffic": VENDOR,
    "app.connector sync": ADMIN, "app.connector report": ADMIN, "app.connector quarantine": ADMIN,
    "app.connector migrate": VENDOR, "app.connector clear": VENDOR,
    "app.observe report": ADMIN, "app.observe alert": ADMIN, "app.observe check": ADMIN, "app.observe traces": ADMIN,
    "app.observe request": VENDOR, "app.observe traffic": VENDOR, "app.observe outcome": VENDOR, "app.observe reset": VENDOR,
    "app.ai switches": ADMIN, "app.ai switch": ADMIN, "app.ai ask": VENDOR, "app.ai migrate": VENDOR, "app.ai compare": VENDOR,
    "app.release status": ADMIN, "app.release rollback": ADMIN, "app.release watch": ADMIN, "app.release stage": ADMIN,
    "app.release cohort": ADMIN, "app.release traffic": VENDOR, "app.release peek": VENDOR, "app.release gate": VENDOR,
    "app.release golive": VENDOR, "app.release shadow": VENDOR, "app.release migrate": VENDOR, "app.release fingerprint": VENDOR,
    "app.metrics funnel": ADMIN, "app.metrics compare": ADMIN, "app.metrics beforeafter": ADMIN,
    "app.metrics load": VENDOR, "app.metrics migrate": VENDOR,
    "app.authz audit": ADMIN, "app.authz probe": VENDOR, "app.authz migrate": VENDOR,
    "app.handover revoke": ADMIN, "app.handover restore": ADMIN, "app.handover owners": ADMIN, "app.handover pack": ADMIN,
    "app.handover init": ADMIN,
}

_PREFIXES = (("uv", "run", "python", "-m"), ("uv", "run", "python3", "-m"), ("python", "-m"), ("python3", "-m"))


@dataclass(frozen=True)
class Command:
    key: str                  # "app.release rollback"
    tokens: tuple[str, ...]   # everything after `-m`, split like a shell would
    roles: tuple[str, ...]    # the roles that may run it


@dataclass(frozen=True)
class Grant:
    user: str
    command: str              # "app.release traffic --as tomas": the exact command and arguments the grant covers
    approved_by: str
    reason: str

    def covers(self, command: Command) -> bool:
        want = tuple(shlex.split(self.command))
        return bool(want) and command.tokens[:len(want)] == want


def tokens_of(run: str) -> tuple[str, ...] | None:
    """The words after `python -m`, or None when the line is not a `python -m` command (or its quotes do not close)."""
    try:
        words = tuple(shlex.split(run))
    except ValueError:
        return None
    for prefix in _PREFIXES:
        if words[:len(prefix)] == prefix and len(words) > len(prefix):
            return words[len(prefix):]
    return None


def lookup(run: str) -> Command | None:
    """The command a runbook line names, or None when the application has no such command."""
    words = tokens_of(run)
    if not words:
        return None
    sub = words[1] if len(words) > 1 and not words[1].startswith("-") else ""
    key = f"{words[0]} {sub}".strip()
    roles = COMMANDS.get(key)
    return Command(key, words, roles) if roles else None


def shown(run: str) -> str:
    """The module and command a line names, for a message: `app.observe summary`."""
    words = tokens_of(run)
    if not words:
        return " ".join(run.split()[:3]) or "(empty)"
    sub = words[1] if len(words) > 1 and not words[1].startswith("-") else ""
    return f"{words[0]} {sub}".strip()


def unknown_text(run: str) -> str:
    """`app.observe summary (app.observe has: alert, check, report, ...)` when the module is known, else just the name."""
    name = shown(run)
    module = name.split(" ")[0]
    subs = sorted({k.split(" ")[1] for k in COMMANDS if k.split(" ")[0] == module})
    return f"{name} ({module} has: {', '.join(subs)})" if subs else name


def other_machine_path(run: str) -> str | None:
    """A word of the line that is a path on someone's own machine (it starts with / or ~), or None."""
    try:
        words = shlex.split(run)
    except ValueError:
        return None
    return next((w for w in words if w.startswith(("/", "~"))), None)


def roles_for(command: Command) -> tuple[str, ...]:
    return command.roles


def may_run(role: str, command: Command, grants: tuple[Grant, ...] = ()) -> bool:
    """True when the role is one the command is for, or a grant covers exactly this command and its arguments."""
    return role in command.roles or any(g.covers(command) for g in grants)


def argv(run: str, python: str) -> list[str]:
    """The line as a list for subprocess, with this interpreter in place of `uv run python`. No shell is involved."""
    words = tokens_of(run)
    return [python, "-m", *words] if words else []


def load_grants(text: str) -> tuple[tuple[Grant, ...], list[str]]:
    """The grants in a grants file, and one sentence for each entry that is not acceptable (those entries are left out)."""
    try:
        data = tomllib.loads(text)
    except tomllib.TOMLDecodeError as e:
        return (), [f"the grants file cannot be read: {e}"]
    good: list[Grant] = []
    problems: list[str] = []
    for n, g in enumerate(data.get("grant", []), start=1):
        fields = {k: str(g.get(k, "")).strip() for k in ("user", "command", "approved_by", "reason")}
        label = f"grant {n}"
        empty = [k for k, v in fields.items() if not v]
        if empty:
            problems.append(f"{label}: missing {', '.join(empty)}")
            continue
        words = fields["command"].split()
        if "*" in fields["command"] or len(words) < 2 or f"{words[0]} {words[1]}" not in COMMANDS:
            problems.append(f"{label}: the command must be one exact command with its arguments, such as app.release traffic --as tomas "
                            f"(not '{fields['command']}')")
            continue
        if fields["user"] not in CUSTOMER_PEOPLE:
            problems.append(f"{label}: {fields['user']} is not a Corvane person")
            continue
        if fields["approved_by"] not in CUSTOMER_PEOPLE or fields["approved_by"] == fields["user"]:
            problems.append(f"{label}: it must be approved by a Corvane person other than {fields['user']}")
            continue
        good.append(Grant(**fields))
    return tuple(good), problems


def grants_for(grants: tuple[Grant, ...], user: str) -> tuple[Grant, ...]:
    return tuple(g for g in grants if g.user == user)
