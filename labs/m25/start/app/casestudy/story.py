"""The three-minute demo script and the three stories (the optional sections). Pure: text in, results out.

A demo script is checked for time at 160 words a minute, for its five parts, for the clean clone it shows and for the word simulated. A story is checked for
length, for a decision of the log it cites, for tool words in the customer-facing one and for the real cause in the debugging one. Nothing here judges
whether the writing is good: it checks what a stranger would notice first.
"""
from __future__ import annotations

import re

from ..practical import accept
from .rules import Result, claims_a_result, name_problems, plain, words

DEMO_TEMPLATE = """# Three-minute demo

<!-- Say it, do not read it. About 160 words a minute: five parts, three minutes at most. -->

## The request
<!-- About 30 seconds: who asked, for what, in one breath. -->

## The decision
<!-- About 40 seconds: the decision you chose and the acceptance test. Point at decisions.md. -->

## Run it
<!-- About 50 seconds: say and show the clean clone, then python3 reproduce.py. -->

## The outcome
<!-- About 40 seconds: the figures, and say the word simulated. -->

## What next
<!-- About 20 seconds: what you would do with another week. -->
"""

STORIES_TEMPLATE = """# Three stories

<!-- Each story: 45 to 200 words, one decision of decisions.md named by its number (D1, D2, ...). -->

## Customer-facing
<!-- What the customer asked, what you told them, in words the customer would use. No tool names. -->

## Debugging
<!-- A failure you found, what actually caused it, how you found it. -->

## Changing direction
<!-- Something you did one way, learned it was wrong or hard to trust, and did another way. Say what changed and why. -->
"""


def minutes_text(n_words: int, per_minute: int) -> str:
    seconds = (n_words * 60 + per_minute // 2) // per_minute
    return f"{seconds // 60}:{seconds % 60:02d}"


def check_demo(text: str, rules: dict) -> list[Result]:
    cfg = rules["demo"]
    secs = accept.sections(text)
    parts = cfg["parts"]
    spoken = sum(words(secs.get(p.lower(), "")) for p in parts)
    limit = cfg["minutes"] * cfg["words_per_minute"]
    shown = minutes_text(spoken, cfg["words_per_minute"])
    out = []
    if spoken > limit:
        out.append(Result("time", False, f"{spoken} words is about {shown} at {cfg['words_per_minute']} words a minute; the limit is {cfg['minutes']}:00"))
    elif spoken < cfg["min_words"]:
        out.append(Result("time", False, f"{spoken} words is too short for a demo: at least {cfg['min_words']}"))
    else:
        out.append(Result("time", True, f"{spoken} words, about {shown} at {cfg['words_per_minute']} words a minute (limit {cfg['minutes']}:00)"))
    thin = [p for p in parts if words(secs.get(p.lower(), "")) < 5]
    out.append(Result("parts", not thin, "text under all five headings" if not thin else "too little under: " + ", ".join(thin)))
    run = secs.get("run it", "").lower()
    ok = "clone" in run and "reproduce.py" in run
    out.append(Result("run", ok, "shows the clean clone and the script" if ok else "Run it must show the clean clone and name the script that reproduces the figures (reproduce.py)"))
    ok = "simulated" in secs.get("the outcome", "").lower()
    out.append(Result("labelled", ok, "the outcome says simulated" if ok else "the outcome part must say which figures are simulated"))
    problems = name_problems("demo.md", text, rules)
    out.append(Result("names", not problems, "no unknown company name, address or link" if not problems else "; ".join(problems)))
    return out


def check_stories(text: str, decision_ids: list[str], rules: dict) -> list[Result]:
    cfg = rules["stories"]
    secs = accept.sections(text)
    body = {n: secs.get(n.lower(), "") for n in cfg["names"]}
    out = []
    missing = [n for n, b in body.items() if not b]
    out.append(Result("parts", not missing, "three stories" if not missing else "no text under: " + ", ".join(missing)))
    bad = [f"{n} ({words(b)} words)" for n, b in body.items() if b and not cfg["min_words"] <= words(b) <= cfg["max_words"]]
    out.append(Result("length", not bad, f"each story is {cfg['min_words']} to {cfg['max_words']} words" if not bad else "outside {}-{} words: ".format(cfg["min_words"], cfg["max_words"]) + ", ".join(bad)))
    uncited = [n for n, b in body.items() if b and not any(i in decision_ids for i in re.findall(r"\bD\d+\b", b))]
    out.append(Result("cites", not uncited, "each story names a decision of the log" if not uncited else "no decision of decisions.md is named in: " + ", ".join(uncited)))
    unlabelled = [n for n, b in body.items() if claims_a_result(b, rules) and "simulated" not in b.lower()]
    out.append(Result("labelled", not unlabelled, "no result is stated without simulated" if not unlabelled else "a result is stated without saying it is simulated in: " + ", ".join(unlabelled)))
    problems = name_problems("stories.md", text, rules)
    out.append(Result("names", not problems, "no unknown company name, address or link" if not problems else "; ".join(problems)))
    tools = [w for w in cfg["tool_words"] if re.search(rf"\b{re.escape(w)}\b", body["Customer-facing"].lower())]
    out.append(Result("plain", not tools, "the customer-facing story has no tool words" if not tools else "tool words in the customer-facing story: " + ", ".join(tools)))
    debugging = body["Debugging"].lower()
    ok = "ignor" in debugging and "data" in debugging
    out.append(Result("cause", ok, "the debugging story names the cause" if ok else "Debugging: say what actually caused the failure you found, not only that it failed"))
    ok = any(re.search(rf"\b{w}\b", body["Changing direction"].lower()) for w in cfg["direction_words"])
    out.append(Result("direction", ok, "says what changed" if ok else "Changing direction: say what you changed, and from what"))
    return out
