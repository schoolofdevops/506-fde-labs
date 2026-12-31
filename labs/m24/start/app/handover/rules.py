"""Can this role run this runbook step as written? A pure function: no database and no page, so a test can run with nothing started.

A runbook is only proof of a handover if the person who is handed the system can run every step. The drill asks this question of each step
before it runs it, and prints the answer in words when it is no.
"""
from __future__ import annotations

from . import perms
from .runbook import Step


def refusal(step: Step, role: str, grants: tuple[perms.Grant, ...] = ()) -> str | None:
    """None when `role` can run `step` as written, otherwise one sentence for a person that starts `step <number>: `.

    Look at the step's `run` line, in this order, and answer at the first problem:
    1. Nothing to run (empty or blank): "step 4: has no command to run".
    2. A path on another machine, from `perms.other_machine_path` (a word that starts with / or ~): "step 4: names a path on another machine: <path>".
    3. A command the application does not have, from `perms.lookup` (it returns None): "step 4: no such command: " and `perms.unknown_text(run)`.
    4. A command the role may not run, from `perms.may_run(role, command, grants)`: "step 4: <command.key> is for the <roles> role, and this
       step is run as <role>", where <roles> is `perms.roles_for(command)` joined with " or ".
    """
    if not step.run.strip():
        return f"step {step.n}: has no command to run"
    path = perms.other_machine_path(step.run)
    if path:
        return f"step {step.n}: names a path on another machine: {path}"
    command = perms.lookup(step.run)
    if command is None:
        return f"step {step.n}: no such command: {perms.unknown_text(step.run)}"
    if not perms.may_run(role, command, grants):
        roles = " or ".join(perms.roles_for(command))
        return f"step {step.n}: {command.key} is for the {roles} role, and this step is run as {role}"
    return None
