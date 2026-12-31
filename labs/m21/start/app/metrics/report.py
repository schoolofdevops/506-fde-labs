"""The adoption funnel, the like-with-like comparison and the before-and-after view, as pure functions over counts and rows.

No database, no page and no clock: `__main__` reads the counts and the practice cases and passes them in. Every rate is printed by
`rates.describe`, so it always shows its two counts and never shows a percentage under 10 cases.
"""
from __future__ import annotations

from .rates import MIN_CASES, describe, percent

CATEGORIES = ("how_to", "billing", "data_export", "login_access", "bug_report")
LEVELS = ("new", "experienced")
ARMS = ("shown", "not shown")
FIRST_PILOT_WEEK = 5   # the practice weeks: nobody is shown the assist before this week, the opt-in group is from it


def table(headers: list[str], rows: list[list[str]]) -> str:
    """Columns separated by at least two spaces, a header row first, no trailing spaces."""
    cells = [headers] + rows
    widths = [max(len(r[i]) for r in cells) for i in range(len(headers))]
    return "\n".join("  ".join(c.ljust(w) for c, w in zip(r, widths)).rstrip() for r in cells)


def median(values: list[int]) -> float:
    ordered = sorted(values)
    n = len(ordered)
    mid = n // 2
    return float(ordered[mid]) if n % 2 else (ordered[mid - 1] + ordered[mid]) / 2


def minutes_text(values: list[int]) -> str:
    """The median in minutes, or "-" when there are fewer than MIN_CASES finished cases to take it from."""
    return "-" if len(values) < MIN_CASES else f"{median(values):g}"


def tenths(a: int, b: int) -> str:
    """a divided by b with one decimal, rounded half up, whole numbers only; "n/a" when b is 0."""
    if b == 0:
        return "n/a"
    t = (a * 20 + b) // (2 * b)
    return f"{t // 10}.{t % 10}"


# --- the funnel: what the application recorded -------------------------------------------------------------

def funnel_rows(f: dict) -> list[list[str]]:
    """Rows of (measure, result, out of what). `f` holds the counts: opened, served, eligible, opened_draft, as_is, with_edits, rejected, kept, completed, sessions, no_draft_log, no_draft_spans, no_draft_sessions, units."""
    accepted = f["as_is"] + f["with_edits"]
    return [
        ["shown the assist", rate(f["served"], f["opened"]), "tickets opened"],
        ["eligible cases (a draft was offered)", rate(f["eligible"], f["opened"]), "tickets opened"],
        ["opened the draft", rate(f["opened_draft"], f["eligible"]), "eligible cases"],
        ["accepted, as the application counts it", rate(accepted, f["eligible"]), "eligible cases"],
        ["  sent as it was", rate(f["as_is"], accepted), "accepted drafts"],
        ["  sent with edits", rate(f["with_edits"], accepted), "accepted drafts"],
        ["kept (at most half rewritten)", rate(f["kept"], f["eligible"]), "eligible cases"],
        ["rejected", rate(f["rejected"], f["eligible"]), "eligible cases"],
        ["accepted, out of every ticket opened", rate(accepted, f["opened"]), "tickets opened (not the right denominator)"],
        ["completed (a reply was sent)", rate(f["completed"], f["opened"]), "tickets opened"],
    ]


def rate(n: int, d: int) -> str:
    """`describe`, except when the count is over its total because the two counts come from different records: a plain line, not an error."""
    return f"{n} of {d} (no rate: the two counts come from different records)" if n > d else describe(n, d)


def out_of_step(f: dict) -> bool:
    """True when the stored sessions and the release log cannot both describe the same observation (a count over its total)."""
    accepted = f["as_is"] + f["with_edits"]
    return any(n > d for n, d in ((f["served"], f["opened"]), (f["eligible"], f["opened"]), (f["opened_draft"], f["eligible"]), (accepted, f["eligible"]),
                                  (f["kept"], f["eligible"]), (f["rejected"], f["eligible"]), (accepted, f["opened"]), (f["completed"], f["opened"])))


def render_funnel(f: dict) -> str:
    accepted = f["as_is"] + f["with_edits"]
    out = [table(["measure", "result", "out of"], funnel_rows(f)), ""]
    agree = f["no_draft_log"] == f["no_draft_spans"] == f["no_draft_sessions"]
    out.append(f"cross-check: {f['no_draft_log']} of {f['served']} shown runs gave no draft in the release log, {f['no_draft_spans']} in the spans and "
               f"{f['no_draft_sessions']} of {f['sessions']} in the stored sessions: {'they agree' if agree else 'THEY DISAGREE, find out why before you quote any of them'}")
    per_eligible, per_accepted = tenths(f["units"], f["eligible"]), tenths(f["units"], accepted)
    small = f" ({accepted} accepted drafts is under {MIN_CASES}: read it as a rough size)" if accepted < MIN_CASES else ""
    out.append(f"spend: {f['units']} model units on the shown runs, {per_eligible} per eligible case and {per_accepted} per accepted draft{small}. "
               "A unit is a token in or out as the model endpoint counted it, not money.")
    out.append("")
    if out_of_step(f):
        out.append("The release log was emptied after the observation was loaded (app.release migrate and make m19-check, m20-check and m21-check do that), so the "
                   "counts from the stored sessions are larger than the release log allows. To count again: uv run python -m app.adoption migrate, then, "
                   "with the page running, uv run python -m app.metrics load")
        out.append("")
    out.append("An eligible case is one where the assist offered a draft. That is a narrow meaning: it leaves out tickets the assist sent to a person and "
               "tickets the model could not answer, which a wider definition might count. Say which meaning a report uses.")
    out.append("Accepted counts a draft sent with edits, so it also counts a draft that was mostly rewritten. Kept does not.")
    if f["completed"] == f["opened"]:
        out.append(f"Completed is {f['completed']} of {f['opened']} only because every observed session ends with a reply; it is not a finding. "
                   "Reopened is not in this data: the observation ends when the reply is sent.")
    else:
        out.append("Reopened is not in this data: the observation ends when the reply is sent.")
    out.append("This is one observation of a few analysts. It finds problems; it is not a rate for the whole team.")
    return "\n".join(out)


# --- the comparison: the practice weeks ---------------------------------------------------------------------

def group_key(by: str, row: dict) -> tuple:
    if by == "all":
        return ("all eligible cases",)
    if by == "level":
        return (row["level"],)
    if by == "category":
        return (row["category"],)
    return (row["category"], row["level"])


def group_order(by: str) -> list[tuple]:
    if by == "all":
        return [("all eligible cases",)]
    if by == "level":
        return [(lv,) for lv in LEVELS]
    if by == "category":
        return [(c,) for c in CATEGORIES]
    return [(c, lv) for c in CATEGORIES for lv in LEVELS]


def cell(rows: list[dict]) -> dict:
    done = [r for r in rows if r["completed"]]
    minutes = [r["minutes"] for r in done]
    return {"cases": len(rows), "completed": len(done), "minutes_finished": len(minutes),
            "median_minutes": None if len(minutes) < MIN_CASES else median(minutes), "reopened": sum(r["reopened"] for r in done)}


def compare(rows: list[dict], by: str) -> list[dict]:
    """Eligible cases of the pilot weeks, shown against not shown, in groups of `by`: all, level, category or category,level."""
    pool = [r for r in rows if r["week"] >= FIRST_PILOT_WEEK and r["eligible"]]
    out = []
    for key in group_order(by):
        mine = [r for r in pool if group_key(by, r) == key]
        if not mine:
            continue
        for arm in ARMS:
            c = cell([r for r in mine if bool(r["exposed"]) == (arm == "shown")])
            out.append({"group": " ".join(key), "arm": arm, **c})
    return out


def shown_outcomes(rows: list[dict]) -> dict:
    """What happened to the drafts that were shown in the pilot weeks (eligible cases with exposed set)."""
    shown = [r for r in rows if r["week"] >= FIRST_PILOT_WEEK and r["eligible"] and r["exposed"]]
    as_is, edited = sum(r["as_is"] for r in shown), sum(r["edited"] for r in shown)
    return {"shown": len(shown), "used": sum(r["used"] for r in shown), "accepted": as_is + edited, "as_is": as_is, "edited": edited,
            "rejected": sum(r["rejected"] for r in shown)}


def level_mix(rows: list[dict]) -> dict:
    """How many of the shown and of the not shown eligible cases were by new analysts."""
    pool = [r for r in rows if r["week"] >= FIRST_PILOT_WEEK and r["eligible"]]
    shown = [r for r in pool if r["exposed"]]
    rest = [r for r in pool if not r["exposed"]]
    return {"shown": [sum(r["level"] == "new" for r in shown), len(shown)], "not_shown": [sum(r["level"] == "new" for r in rest), len(rest)]}


def weeks_text(rows: list[dict]) -> str:
    last = max(r["week"] for r in rows)
    return f"weeks {FIRST_PILOT_WEEK} to {last}"


def render_compare(rows: list[dict], by: str) -> str:
    result = compare(rows, by)
    headers = ["group", "arm", "cases", "median minutes", "reopened (of finished cases)"]
    if by == "all":
        headers.insert(3, "finished")
    body = []
    for c in result:
        line = [c["group"], c["arm"], str(c["cases"])]
        if by == "all":
            line.append(describe(c["completed"], c["cases"]))
        line += ["-" if c["median_minutes"] is None else f"{c['median_minutes']:g}", describe(c["reopened"], c["completed"])]
        body.append(line)
    weeks = weeks_text(rows)
    out = [f"Eligible cases in {weeks} of the practice data (seeded practice data, not Corvane's), shown the draft against not shown", "",
           table(headers, body), ""]
    if by == "all":
        o = shown_outcomes(rows)
        out += ["What happened to the drafts that were shown",
                table(["measure", "result", "out of"],
                      [["opened the draft", describe(o["used"], o["shown"]), "drafts shown"],
                       ["accepted (as it was or with edits)", describe(o["accepted"], o["shown"]), "drafts shown"],
                       ["  sent as it was", describe(o["as_is"], o["accepted"]), "accepted drafts"],
                       ["  sent with edits", describe(o["edited"], o["accepted"]), "accepted drafts"],
                       ["rejected", describe(o["rejected"], o["shown"]), "drafts shown"]]), ""]
        m = level_mix(rows)
        out.append(f"Who was shown the draft: {describe(*m['shown'])} of the shown cases were by new analysts, against "
                   f"{describe(*m['not_shown'])} of the cases not shown. New analysts take longer on every case.")
    out.append("What this shows: how eligible cases that were shown the draft compare with those that were not, in the same weeks. "
               "What it does not show: that the draft made the difference. The people who were shown it are the opt-in group, "
               "who chose it, so the two groups differ in who they are as well as in what they were shown.")
    out.append(f"A - means fewer than {MIN_CASES} finished cases, too few for a median. Read the two rows of one group against each other, not rows of different groups.")
    return "\n".join(out)


# --- before and after: why one chart is not enough -----------------------------------------------------------

def periods(rows: list[dict]) -> dict:
    return {"before": [r for r in rows if r["week"] < FIRST_PILOT_WEEK], "after": [r for r in rows if r["week"] >= FIRST_PILOT_WEEK]}


def before_after(rows: list[dict], by: str) -> list[dict]:
    """All cases (eligible or not), weeks before the pilot against the pilot weeks, pooled (`all`) or by case type (`category`)."""
    out = []
    for name, mine in periods(rows).items():
        groups = [("all cases", mine)] if by == "all" else [(c, [r for r in mine if r["category"] == c]) for c in CATEGORIES]
        for group, g in groups:
            out.append({"group": group, "period": name, "of_period": len(mine), **cell(g)})
    return out


def mix_change(rows: list[dict]) -> tuple[str, str, str]:
    """The case type whose share of all cases changed most: (name, share before, share after) as percentages."""
    p = periods(rows)
    best = None
    for c in CATEGORIES:
        b = sum(r["category"] == c for r in p["before"]), len(p["before"])
        a = sum(r["category"] == c for r in p["after"]), len(p["after"])
        d = abs(a[0] / a[1] - b[0] / b[1])
        if best is None or d > best[0]:
            best = (d, c, b, a)
    _, c, b, a = best
    return c, percent(*b), percent(*a)


def render_before_after(rows: list[dict], by: str) -> str:
    result = before_after(rows, by)
    weeks_after = weeks_text(rows)
    before_label = f"weeks 1 to {FIRST_PILOT_WEEK - 1}"
    label = {"before": before_label, "after": weeks_after}
    body = []
    for c in result:
        share = str(c["cases"]) if by == "all" else describe(c["cases"], c["of_period"])
        body.append([c["group"], label[c["period"]], share, "-" if c["median_minutes"] is None else f"{c['median_minutes']:g}",
                     describe(c["reopened"], c["completed"])])
    out = [f"Before and after, every case of the practice data (seeded practice data, not Corvane's): {before_label} against {weeks_after}", "",
           table(["group", "period", "cases" if by == "all" else "cases (share of the period)", "median minutes", "reopened (of finished cases)"], body), ""]
    pooled = {c["period"]: c["median_minutes"] for c in before_after(rows, "all")}
    if by == "all":
        out.append(f"Pooled, the median moved from {pooled['before']:g} to {pooled['after']:g} minutes. That is all a before-and-after chart shows. "
                   "Run it by case type with: uv run python -m app.metrics beforeafter --by category")
    else:
        moves = []
        for c in CATEGORIES:
            both = {x["period"]: x["median_minutes"] for x in result if x["group"] == c}
            if both["before"] is not None and both["after"] is not None:
                moves.append(abs(both["after"] - both["before"]))
        top = max(moves) if moves else 0
        name, was, now = mix_change(rows)
        out.append(f"The mix of cases changed most for {name}: {was} of the cases before, {now} after.")
        out.append(f"Pooled, the median moved by {abs(pooled['after'] - pooled['before']):g} minutes. Inside one case type (where both periods have {MIN_CASES} or more finished cases) "
                   f"it moved by at most {top:g}.")
        if moves and abs(pooled["after"] - pooled["before"]) > top:
            out.append("The pooled move is bigger than any move inside a case type, so part of it is a change in which cases arrived, not a change in how they were handled.")
    out.append("A before-and-after chart cannot say what caused a change: the weeks also differ in season, releases and who was working. "
               "To compare the assist itself, groups need to be treated alike in the same weeks. That is a staged comparison.")
    return "\n".join(out)
