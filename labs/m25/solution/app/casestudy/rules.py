"""The eight rules that decide whether a case study repository is ready to be public. Pure: a dictionary of file names and text in, results out.

The rules are data (packs/purchasing/docs/case-study.rules.json). Each result says what is missing and never gives the answer. The check knows the names the
course made up and what a company name, an email address or a link looks like; it cannot know a real name, so you still decide what goes in a public repository.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path

from ..practical import accept, data
from . import figures, sources

COMMENT = re.compile(r"<!--.*?-->", re.S)
HEADING = re.compile(r"^#{1,6}\s+(.*?)\s*$")
PROSE = ("README.md", "decisions.md", "stories.md", "demo.md")


@dataclass(frozen=True)
class Result:
    id: str
    ok: bool
    why: str


def load() -> dict:
    return json.loads((data.PACK / "docs" / "case-study.rules.json").read_text(encoding="utf-8"))


def read_repo(root: Path) -> dict[str, str]:
    """Every file of a repository folder (the .git folder skipped) as path -> text. A file with a secret-looking name is listed and never opened."""
    root = Path(root)
    files: dict[str, str] = {}
    for p in sorted(root.rglob("*")):
        rel = p.relative_to(root)
        if not p.is_file() or ".git" in rel.parts:
            continue
        name = rel.as_posix()
        if sources.is_secret_name(name) or p.stat().st_size > 2_000_000:
            files[name] = ""
        else:
            files[name] = p.read_text(encoding="utf-8", errors="replace")
    return files


def words(text: str) -> int:
    return len(re.findall(r"\w+", text))


def plain(text: str) -> str:
    return COMMENT.sub("", text)


def texts(files: dict[str, str], where) -> list[tuple[str, str]]:
    return [(name, text) for name, text in files.items() if where(name) and text]


def prose_and_evidence(name: str) -> bool:
    return name in PROSE or (name.startswith("evidence/") and name.rsplit(".", 1)[-1] in ("md", "toml", "txt"))


# --- the eight rules ----------------------------------------------------------------------------------------

def rule_parts(files, rules) -> Result:
    missing = [f for f in rules["required_files"] if f not in files]
    return Result("parts", not missing, f"all {len(rules['required_files'])} files are there" if not missing else "not in the repository: " + ", ".join(missing))


def rule_story(files, rules) -> Result:
    if "README.md" not in files:
        return Result("story", False, "README.md is not there")
    secs = accept.sections(files["README.md"])
    short = []
    for name, least in rules["readme_sections"]:
        n = words(secs.get(name.lower(), ""))
        if n < least:
            short.append(f"{name} ({n} of {least} words)")
    return Result("story", not short, "all seven README sections have text" if not short else "too little under: " + ", ".join(short))


def entries(text: str) -> list[tuple[str, str]]:
    parts = re.split(r"^##\s+(D\d+)\s*$", plain(text), flags=re.M)
    return [(parts[i], parts[i + 1]) for i in range(1, len(parts) - 1, 2)]


def field(body: str, label: str) -> str:
    m = re.search(rf"^{label}:[ \t]*(.*)$", body, re.M)
    return m.group(1).strip().strip("`") if m else ""


def inside(path: str, files) -> bool:
    return bool(path) and not path.startswith(("/", "\\")) and ":" not in path and ".." not in path.split("/") and path in files


def rule_decisions(files, rules) -> Result:
    cfg = rules["decisions"]
    found = entries(files.get("decisions.md", ""))
    if len(found) < cfg["min_entries"]:
        return Result("decisions", False, f"needs at least {cfg['min_entries']} entries (## D1, ## D2, ...), has {len(found)}")
    problems = []
    for key, body in found:
        if words(field(body, "Decision")) < cfg["min_decision_words"]:
            problems.append(f"{key}: Decision has too few words")
        n = words(field(body, "Why"))
        if n < cfg["min_why_words"]:
            problems.append(f"{key}: Why has {n} of {cfg['min_why_words']} words")
        evidence = field(body, "Evidence")
        if not inside(evidence, files):
            problems.append(f"{key}: Evidence {evidence or '(empty)'} is not a file inside this repository")
    return Result("decisions", not problems, f"{len(found)} entries, each with a decision, a reason and evidence" if not problems else "; ".join(problems))


def claims_a_result(body: str, rules) -> bool:
    low = body.lower()
    has = lambda ws: any(re.search(rf"\b{re.escape(w)}\b", low) for w in ws)  # noqa: E731
    if re.search(r"\d\s*%", body) or has(rules["claim_words"]) or re.search(r"\bfrom\s+\d+\s+to\s+\d+", low):
        return True
    return has(rules["result_words"]) and (bool(re.search(r"\d", body)) or has(rules["quantity_words"]))


def rule_labelled(files, rules) -> Result:
    problems = []
    rows = figures.from_csv(files.get("outcomes.csv", ""))
    if not rows:
        problems.append("outcomes.csv has no outcomes")
    for r in rows:
        if r.get("basis", "").strip() != "simulated":
            problems.append(f"outcomes.csv: {r.get('measure')} is marked {r.get('basis', '').strip() or 'with nothing'}, not simulated")
        if not r.get("assumption", "").strip():
            problems.append(f"outcomes.csv: {r.get('measure')} names no assumption")
    for name in PROSE:
        if name not in files:
            continue
        section = "the top"
        for para in re.split(r"\n\s*\n", plain(files[name])):
            body = []
            for line in para.splitlines():
                m = HEADING.match(line)
                if m:
                    section = m.group(1)
                else:
                    body.append(line)
            text = " ".join(body)
            if claims_a_result(text, rules) and "simulated" not in text.lower():
                problems.append(f"{name}, {section}: a paragraph states a result without saying it is simulated")
    return Result("labelled", not problems, "every outcome says simulated and names its assumption" if not problems else "; ".join(problems))


def company_pattern(rules):
    suffix = "|".join(sorted((re.escape(s).replace("\\ ", r"\.?\s+") for s in rules["company_suffixes"]), key=len, reverse=True))
    return re.compile(rf"\b[A-Z][A-Za-z&'-]+(?: [A-Z][A-Za-z&'-]+){{0,3}} (?:{suffix})\b")


def name_problems(name: str, text: str, rules: dict) -> list[str]:
    """Company-style names the course did not make up, email addresses and links to hosts that are not allowed, in one file's text."""
    register = rules["synthetic_names"]
    text = plain(text)
    seen = []
    for m in company_pattern(rules).finditer(text):
        phrase = m.group(0)
        if phrase not in seen and not any(n.lower() in phrase.lower() for n in register):
            seen.append(phrase)
    problems = [f"{name}: '{p}' looks like a company name the course did not make up" for p in seen]
    for m in re.finditer(r"[\w.+-]+@([\w-]+(?:\.[\w-]+)+)", text):
        if m.group(1).lower() not in rules["allowed_email_domains"]:
            problems.append(f"{name}: the email address {m.group(0)} is not on a reserved test domain")
    for m in re.finditer(r"https?://([A-Za-z0-9.-]+)", text):
        host = m.group(1).lower().removeprefix("www.")
        if host not in rules["allowed_link_hosts"]:
            problems.append(f"{name}: a link to {host} is not one of the hosts this case study may point at")
    return problems


def rule_names(files, rules) -> Result:
    problems = []
    customer = accept.sections(files.get("README.md", "")).get("customer", "")
    if not any(n in customer for n in rules["synthetic_names"]) or "synthetic" not in customer.lower():
        problems.append("README.md, Customer: name the customer with a made-up name from the course and say it is synthetic")
    for name, text in texts(files, prose_and_evidence):
        problems += name_problems(name, text, rules)
    return Result("names", not problems, "the customer is made up and no other name, address or link is in the text" if not problems else "; ".join(problems))


def rule_secrets(files, rules) -> Result:
    problems = [f"{p} has the name of a secret file" for p in files if sources.is_secret_name(p)]
    patterns = [re.compile(p) for p in rules["secret_text"]]
    for name, text in texts(files, lambda n: True):
        for pat in patterns:
            for m in pat.finditer(text):
                if not any(mark in m.group(0).lower() for mark in rules["placeholder_marks"]):
                    problems.append(f"{name} has a line that looks like a secret")
                    break
    return Result("secrets", not problems, "no secret-looking file or line" if not problems else "; ".join(dict.fromkeys(problems)))


def rule_portable(files, rules) -> Result:
    problems = []
    patterns = [re.compile(p) for p in rules["home_paths"]]
    for name, text in texts(files, lambda n: True):
        for pat in patterns:
            m = pat.search(text)
            if m:
                problems.append(f"{name} holds {m.group(0)}, a path that exists on one machine only")
                break
    return Result("portable", not problems, "no path from one machine" if not problems else "; ".join(problems))


def rule_figures(files, rules) -> Result:
    need = ("outcomes.csv", "assumptions.json", "data/warehouse_counts.csv", "data/purchase_orders.csv")
    missing = [n for n in need if n not in files]
    if missing:
        return Result("figures", False, "needs " + ", ".join(missing) + " to check the figures")
    try:
        percent = json.loads(files["assumptions.json"])[figures.KEY]
        problems = figures.compare(figures.from_csv(files["outcomes.csv"]), files["data/warehouse_counts.csv"], files["data/purchase_orders.csv"], percent)
    except (ValueError, KeyError, TypeError) as e:
        return Result("figures", False, f"assumptions.json must be JSON with a whole number under {figures.KEY} ({e})")
    return Result("figures", not problems, "the figures equal what the data files give" if not problems else "; ".join(problems))


RULES = (rule_parts, rule_story, rule_decisions, rule_labelled, rule_names, rule_secrets, rule_portable, rule_figures)


def check(files: dict[str, str], rules: dict) -> list[Result]:
    return [rule(files, rules) for rule in RULES]
