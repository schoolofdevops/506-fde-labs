"""Reading the runbook (deliverables/support/runbook.md). Pure: a string in, steps out.

The runbook is an ordinary document made with `uv run fde doc new runbook support`. Under the heading `## Steps` every step is a
sub-heading `### Step <number>. <title>` followed by lines of the form `- topic: ...`, `- run: ...`, `- expect: ...` and `- if it fails: ...`.
The `topic` says which of the operating jobs the step is; the drill needs every topic in REQUIRED_TOPICS to be covered.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

REQUIRED_TOPICS = ("health", "refresh", "report", "errors", "recover", "switch-off", "switch-on", "revoke", "funnel", "rollback")

_COMMENT = re.compile(r"<!--.*?-->", re.S)
_HEADING = re.compile(r"^(#{1,6})\s+(.*?)\s*#*\s*$")
_STEP = re.compile(r"^Step\s+(\d+)\.\s*(.+)$", re.I)
_FIELD = re.compile(r"^\s*[-*]\s*([A-Za-z][A-Za-z ]*?)\s*:\s*(.*?)\s*$")


@dataclass(frozen=True)
class Step:
    n: int
    title: str
    topic: str = ""
    run: str = ""
    expect: str = ""
    on_fail: str = ""


@dataclass(frozen=True)
class Runbook:
    owner: str = ""
    steps: tuple[Step, ...] = ()
    problems: tuple[str, ...] = field(default=())


def _value(text: str) -> str:
    text = text.strip()
    if len(text) >= 2 and text[0] == "`" and text[-1] == "`":
        text = text[1:-1].strip()
    return text


def parse(text: str) -> Runbook:
    """The owner and the steps of a runbook, and a sentence for each thing that stops the drill from reading it."""
    lines = _COMMENT.sub("", text).splitlines()
    owner = ""
    steps: list[Step] = []
    problems: list[str] = []
    section, current = "", None   # the level-2 heading we are under, and the step being read: [n, title, {field: value}]

    def close() -> None:
        nonlocal current
        if current is None:
            return
        n, title, f = current
        if any(s.n == n for s in steps):
            problems.append(f"step {n} appears twice")
        steps.append(Step(n, title, f.get("topic", "").lower(), f.get("run", ""), f.get("expect", ""), f.get("if it fails", "")))
        current = None

    for line in lines:
        m = _HEADING.match(line)
        if m:
            level, title = len(m.group(1)), m.group(2).strip()
            if level <= 2:
                close()
                section = title.lower() if level == 2 else section
                continue
            if section == "steps" and level == 3:
                close()
                s = _STEP.match(title)
                if s:
                    current = [int(s.group(1)), s.group(2).strip(), {}]
                continue
        if section == "owner" and not owner:
            word = line.strip().strip("`*_- ").split(" ")[0].strip("`*_,.").lower()
            owner = word if word and not word.startswith("<") else ""
        elif section == "steps" and current is not None:
            f = _FIELD.match(line)
            if f:
                current[2][f.group(1).strip().lower()] = _value(f.group(2))
    close()
    if "steps" not in {t.strip().lower() for t in re.findall(r"^##\s+(.*?)\s*$", text, flags=re.M)}:
        problems.append("the runbook has no '## Steps' section")
    return Runbook(owner, tuple(steps), tuple(problems))


def missing_topics(rb: Runbook) -> list[str]:
    """The operating jobs no step covers, in the order the drill needs them."""
    have = {s.topic for s in rb.steps}
    return [t for t in REQUIRED_TOPICS if t not in have]
